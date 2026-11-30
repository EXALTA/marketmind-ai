"""Graph nodes. Each node is a plain function: state in, partial state update out.

Model decides: plan wording, strategy, draft text.
Code decides: plan validation, replanning, every critic check, the payload hash, approval validity,
budgets and permissions. People decide: approve / edit / reject.
"""

from __future__ import annotations

import json
import uuid

import guardrails as rules  # project-root guardrails (step 5 adds more layers)

from . import x5_approval as approval
from .x_config import load_config
from .x6_hooks import call_tool, new_usage, scrub, trace
from .x_llm import BudgetExceeded, LLMError, chat_json
from .x3_retrieval import tokenize
from .x4_react import observed_passages, react
from . import x4_memory as memory
from . import x6_guardrails as guards
from .x4_rules import critique  # noqa: F401  (rules engine, also served by the engine MCP server)
from .x4_state import Brief, CampaignState, Handoff, Plan, PlanStep

ALLOWED_STEPS = ["retrieve_evidence", "write_strategy", "write_drafts", "critic_review", "prepare_action",
                 "human_approval", "publish"]
REQUIRED_STEPS = {"critic_review", "prepare_action", "human_approval"}


def _event(kind: str, **data) -> dict:
    return {"type": kind, **data}


def _mark(plan: dict, step: str, status: str, note: str = "") -> dict:  # update one plan step's status
    plan = json.loads(json.dumps(plan))
    for s in plan["steps"]:
        if s["name"] == step:
            s["status"], s["note"] = status, note or s.get("note", "")
    return plan


def _evidence_text(evidence: list[dict]) -> str:
    return "\n".join(f"[{e['id']}] {e['text']}" for e in evidence) or "(no evidence found)"


# ---------------------------------------------------------------- 1. input guardrail

def input_guard(state: CampaignState) -> dict:
    brief = Brief(**state["brief"])
    result = guards.check_input(brief.model_dump_json())  # layered: rules + optional classifiers
    run_id = state.get("run_id") or uuid.uuid4().hex[:12]
    update = {"run_id": run_id, "usage": state.get("usage") or new_usage(), "critic_rounds": 0, "issues": [],
              "architecture": state.get("architecture") or load_config().get("architecture", "team")}
    if not result["allowed"]:
        reason = ", ".join(result["reasons"])
        update.update(blocked=True, block_reason=reason,
                      reply=f"Request blocked by the input guardrail ({reason}). Please rephrase without that request.",
                      events=[_event("blocked", reason=reason)])
    else:
        update.update(blocked=False, events=[_event("input_ok")])
    trace({"type": "node", "node": "input_guard", "blocked": update["blocked"]}, run_id)
    return update


# ---------------------------------------------------------------- 2. planner (model proposes, code validates)

def _memory_update(state: CampaignState) -> dict:  # long-term memory for this brief (empty when memory is off)
    mem = memory.memory_context(state["brief"])
    lessons = state.get("lessons_text") if state.get("lessons_text") not in (None, "", "(none yet)") else mem["lessons"]
    return {"lessons_text": lessons, "preferences_text": mem["preferences"], "episodes_text": mem["episodes"],
            "preferences": mem["prefs_list"]}


def planner(state: CampaignState) -> dict:
    brief = Brief(**state["brief"])
    mem = _memory_update(state)
    if state.get("architecture") == "workflow":  # C0: fixed plan, no model decision
        plan = Plan(steps=[PlanStep(name=n, goal="fixed workflow") for n in ALLOWED_STEPS if n != "write_strategy"])
        return {**mem, "plan": plan.model_dump(), "mode": "grounded", "events": [_event("plan", plan=plan.model_dump())]}
    try:
        proposal, usage = chat_json("planner", state["usage"], {"brief": brief.model_dump()}, state["run_id"],
                                    brief=brief.model_dump_json())
        names = [s.get("name") for s in proposal.get("steps", []) if s.get("name") in ALLOWED_STEPS]
        goals = {s.get("name"): s.get("goal", "") for s in proposal.get("steps", [])}
    except (LLMError, BudgetExceeded, ValueError) as error:  # fall back to the fixed plan
        names, goals, usage = [], {}, state["usage"]
        trace({"type": "planner_fallback", "error": str(error)}, state["run_id"])
    names = [n for n in ALLOWED_STEPS if n in set(names) | REQUIRED_STEPS | {"retrieve_evidence", "write_drafts"}]
    if state.get("architecture") == "single":
        names = [n for n in names if n != "write_strategy"]
    plan = Plan(steps=[PlanStep(name=n, goal=goals.get(n, "")) for n in names])
    return {**mem, "plan": plan.model_dump(), "usage": usage, "mode": "grounded",
            "events": [_event("plan", plan=plan.model_dump())]}


# ---------------------------------------------------------------- 3. researcher (ReAct over read tools) + replanning

def _channels(brief: Brief) -> list[str]:
    return [c for c in brief.channels if c in load_config()["channels"]["allowed"]] or ["Instagram"]


def _screen(evidence: list[dict], agent: str, steps: list[dict] | None = None) -> tuple[list[dict], list[dict]]:
    """Data-path defence: passages that contain instructions are removed from evidence. Passages already
    removed from ReAct tool observations (before the model saw them) are recorded too."""
    clean, quarantined = guards.screen_passages(evidence)
    found = [{"id": q["id"], "risks": q["risks"]} for q in quarantined]
    for step in steps or []:
        found += [{"id": pid, "risks": ["removed_from_observation"]} for pid in step.get("quarantined", [])]
    unique = list({f["id"]: f for f in found}.values())
    return clean, [_event("quarantined", agent=agent, passages=unique)] if unique else []


def _ground_or_replan(brief: Brief, evidence: list[dict], plan: dict, usage: dict, run_id: str,
                      agent: str) -> tuple[list[dict], str, dict, dict, list[dict]]:
    """Code checks whether the evidence is about the product. If not, one direct search is tried; if that
    also fails, the plan is changed (version + 1) to awareness-only drafts with no product claims."""
    product_words = set(tokenize(brief.product))
    events: list[dict] = []
    if any(product_words & set(tokenize(e["text"])) for e in evidence):
        return evidence, "grounded", plan, usage, events
    retry, usage = call_tool(agent, "search_knowledge", usage, run_id, query=brief.product, top_k=5)
    about = [e for e in (retry.get("data") or []) if product_words & set(tokenize(e["text"]))]
    if about:
        return about, "grounded", plan, usage, events
    plan = json.loads(json.dumps(plan))
    plan["version"] += 1
    reason = (f"No source passage mentions '{brief.product}'. Replanned: awareness-only drafts with "
              f"no product claims; ask the user to add product sources in X1.")
    plan["replans"].append(reason)
    for step in plan["steps"]:
        if step["name"] == "write_drafts":
            step["goal"] = "write awareness-only drafts with no product claims"
    events.append(_event("replan", reason=reason, plan_version=plan["version"]))
    return [], "awareness_only", plan, usage, events


def researcher(state: CampaignState) -> dict:
    brief = Brief(**state["brief"])
    run_id = state["run_id"]
    final, usage, steps = react("researcher", ["search_knowledge", "get_passage"], state["usage"], run_id,
                                {"brief": brief.model_dump()}, brief=brief.model_dump_json())
    seen = observed_passages(steps)  # only passages that really came back from a tool
    chosen = [seen[i] for i in (final or {}).get("passage_ids", []) if i in seen] or list(seen.values())
    evidence = sorted(chosen, key=lambda p: p.get("score", 0), reverse=True)[:6]
    evidence, q_events = _screen(evidence, "researcher", steps)
    evidence, mode, plan, usage, events = _ground_or_replan(brief, evidence, state["plan"], usage, run_id, "researcher")
    events = q_events + events
    plan = _mark(plan, "retrieve_evidence", "done" if mode == "grounded" else "failed",
                 f"{len(evidence)} passages, {len(steps)} ReAct steps" if mode == "grounded" else "no product evidence")
    handoff = Handoff(sender="researcher", receiver="strategist", purpose="evidence",
                      payload={"passage_ids": [e["id"] for e in evidence], "mode": mode})
    return {"evidence": evidence, "mode": mode, "plan": plan, "usage": usage, "handoffs": [handoff.model_dump()],
            "events": events + [_event("react", agent="researcher", steps=[{k: s[k] for k in ("thought", "action", "args")}
                                                                          for s in steps]),
                                _event("evidence", count=len(evidence))]}


# ---------------------------------------------------------------- 4. strategist (reads past campaigns)

def strategist(state: CampaignState) -> dict:
    brief, evidence, run_id = Brief(**state["brief"]), state.get("evidence", []), state["run_id"]
    past, usage = call_tool("strategist", "past_campaigns", state["usage"], run_id, product=brief.product, limit=3)
    past_text = "\n".join(f"- [{p['channel']}] {p['text'][:160]}" for p in (past.get("data") or [])) or "(none)"
    if state.get("episodes_text") not in (None, "(none)", "(memory off)"):
        past_text += "\n" + state["episodes_text"]
    context = {"brief": brief.model_dump(), "evidence_list": evidence, "mode": state.get("mode")}
    strategy, usage = chat_json("strategist", usage, context, run_id,
                                brief=brief.model_dump_json() + f"\nmode: {state.get('mode')}",
                                evidence=_evidence_text(evidence), lessons=state.get("lessons_text", "(none yet)"),
                                past=past_text, preferences=state.get("preferences_text", "(none)"))
    handoff = Handoff(sender="strategist", receiver="copywriter", purpose="strategy", payload=strategy)
    return {"strategy": strategy, "usage": usage, "plan": _mark(state["plan"], "write_strategy", "done"),
            "handoffs": [handoff.model_dump()]}


# ---------------------------------------------------------------- 5. copywriter (ReAct: can check its own drafts)

def _writer_context(state: CampaignState, brief: Brief, evidence: list[dict]) -> dict:
    return {"brief": brief.model_dump(), "product": brief.product, "evidence_list": evidence,
            "channels_list": _channels(brief), "mode": state.get("mode"), "issues_list": state.get("issues", []),
            "preferences_list": state.get("preferences", []),
            "fake_bad_first_draft": state["brief"].get("_test_bad_first_draft", False)}


def _writer_values(state: CampaignState, brief: Brief, evidence: list[dict]) -> dict:
    return {"channels": ", ".join(_channels(brief)), "brief": brief.model_dump_json(),
            "strategy": json.dumps(state.get("strategy", {}), ensure_ascii=False),
            "evidence": _evidence_text(evidence), "issues": "\n".join(state.get("issues", [])) or "(none)",
            "limits": json.dumps(load_config()["channels"]["max_chars"]),
            "preferences": state.get("preferences_text", "(none)"), "lessons": state.get("lessons_text", "(none)")}


def copywriter(state: CampaignState) -> dict:
    brief, evidence = Brief(**state["brief"]), state.get("evidence", [])
    final, usage, steps = react("copywriter", ["check_claims", "channel_limit", "get_passage"], state["usage"],
                                state["run_id"], _writer_context(state, brief, evidence),
                                **_writer_values(state, brief, evidence))
    drafts = [d for d in (final or {}).get("drafts", []) if isinstance(d, dict)]
    return {"drafts": drafts, "usage": usage, "plan": _mark(state["plan"], "write_drafts", "done"),
            "events": [_event("react", agent="copywriter", steps=[{k: s[k] for k in ("thought", "action")} for s in steps])]}


# ---------------------------------------------------------------- baselines for experiment E1

def single_agent(state: CampaignState) -> dict:  # C1: one agent, all read tools, same budget
    brief, run_id = Brief(**state["brief"]), state["run_id"]
    tools = ["search_knowledge", "get_passage", "check_claims", "channel_limit", "past_campaigns"]
    context = _writer_context(state, brief, state.get("evidence", []))
    final, usage, steps = react("single_agent", tools, state["usage"], run_id, context,
                                max_steps=int(load_config().get("react_max_steps", 4)) + 2,
                                **_writer_values(state, brief, state.get("evidence", [])))
    seen = {**{e["id"]: e for e in state.get("evidence", [])}, **observed_passages(steps)}
    drafts = [d for d in (final or {}).get("drafts", []) if isinstance(d, dict)]
    cited = [c.get("passage_id") for d in drafts for c in d.get("claims", []) if isinstance(c, dict)]
    # keep the passages the drafts cite first, then fill up to 8 (cutting blindly dropped cited passages)
    keep = list(dict.fromkeys([i for i in cited if i in seen] + list(seen)))[:max(8, len(set(cited)))]
    evidence, q_events = _screen([seen[i] for i in keep], "single_agent", steps)
    plan = _mark(_mark(state["plan"], "retrieve_evidence", "done"), "write_drafts", "done" if drafts else "failed")
    return {"drafts": drafts, "evidence": evidence, "mode": "grounded", "usage": usage, "plan": plan,
            "events": q_events + [_event("react", agent="single_agent",
                                         steps=[{k: s[k] for k in ("thought", "action")} for s in steps])]}


def workflow_retrieve(state: CampaignState) -> dict:  # C0: one fixed search, no agent decisions
    brief, run_id = Brief(**state["brief"]), state["run_id"]
    result, usage = call_tool("workflow", "search_knowledge", state["usage"], run_id,
                              query=f"{brief.product} {brief.audience} {brief.objective}", top_k=6)
    evidence, q_events = _screen(result.get("data") or [], "workflow")
    evidence, mode, plan, usage, events = _ground_or_replan(brief, evidence, state["plan"], usage, run_id, "workflow")
    events = q_events + events
    return {"evidence": evidence, "mode": mode, "usage": usage, "events": events,
            "plan": _mark(plan, "retrieve_evidence", "done" if evidence else "failed")}


def workflow_write(state: CampaignState) -> dict:  # C0: one fixed prompt, no tools
    brief, evidence = Brief(**state["brief"]), state.get("evidence", [])
    result, usage = chat_json("workflow_writer", state["usage"], _writer_context(state, brief, evidence),
                              state["run_id"], **_writer_values(state, brief, evidence))
    drafts = [d for d in result.get("drafts", []) if isinstance(d, dict)]
    return {"drafts": drafts, "usage": usage, "plan": _mark(state["plan"], "write_drafts", "done")}


# ---------------------------------------------------------------- 6. critic: checks written in code

def critic_enabled() -> bool:  # E4 ablation: MARKETMIND_CRITIC=off skips the claim-verifier critic
    import os
    env = os.getenv("MARKETMIND_CRITIC", "").lower()
    return env != "off" if env in ("on", "off") else bool((load_config().get("critic") or {}).get("enabled", True))


def critic(state: CampaignState) -> dict:  # calls the rules engine through the engine tool (same code as x4_rules)
    brief = Brief(**state["brief"])
    if not critic_enabled():
        return {"issues": [], "critic_rounds": state.get("critic_rounds", 0),
                "plan": _mark(state["plan"], "critic_review", "skipped", "critic disabled (ablation)"),
                "events": [_event("critic", issues=[], round=0, disabled=True)]}
    result, usage = call_tool("critic", "check_claims", state["usage"], state["run_id"],
                              drafts=state.get("drafts", []), passage_ids=[e["id"] for e in state.get("evidence", [])],
                              channels=brief.channels, mode=state.get("mode", "grounded"),
                              preferences=state.get("preferences", []), brief_text=brief.product)
    if result.get("ok"):
        issues = result["data"]["issues"]
    elif not state.get("drafts"):
        issues = ["No drafts were produced."]
    else:  # fail safe: if the checker cannot run, nothing may go to approval
        issues = [f"critic could not run the rules engine: {result.get('error')}"]
    for d in state.get("drafts", []):  # output guardrail on each draft (links, leaks, moderation)
        for hit in guards.check_reply(str(d.get("text", "")))["hits"]:
            issues.append(f"[{d.get('channel')}] output guardrail: {hit}.")
    issues = sorted(set(issues))
    rounds = state.get("critic_rounds", 0) + (1 if issues else 0)
    status = "done" if not issues else "failed"
    return {"issues": issues, "critic_rounds": rounds, "usage": usage,
            "plan": _mark(state["plan"], "critic_review", status, f"{len(issues)} issues, round {rounds}"),
            "events": [_event("critic", issues=issues, round=rounds)]}


WRITER_NODE = {"team": "copywriter", "single": "single_agent", "workflow": "workflow_write"}


def route_after_critic(state: CampaignState) -> str:
    if not state.get("issues"):
        return "prepare_action"
    if state.get("critic_rounds", 0) <= load_config()["budgets"]["critic_max_rounds"]:
        return WRITER_NODE[state.get("architecture") or "team"]  # self-correction loop
    return "finish"  # give up honestly; nothing goes to approval


# ---------------------------------------------------------------- 7. action agent: exact payload + hash

def prepare_action(state: CampaignState) -> dict:
    brief = Brief(**state["brief"])
    payload = {"action": "publish_draft", "run_id": state["run_id"], "product": brief.product,
               "drafts": [{"channel": d["channel"], "text": d["text"], "claims": d.get("claims", [])}
                          for d in state["drafts"]]}
    digest = approval.payload_hash(payload)
    handoff = Handoff(sender="action_agent", receiver="human_reviewer", purpose="approval_request",
                      payload={"payload_hash": digest})
    return {"action": payload, "action_hash": digest, "approval": None,
            "plan": _mark(state["plan"], "prepare_action", "done"), "handoffs": [handoff.model_dump()],
            "events": [_event("approval_requested", payload_hash=digest)]}


def apply_decision(state: CampaignState, decision: dict) -> dict:
    """Pure logic behind the approval gate. decision = {"decision": approve|edit|reject,
    "payload_hash": hash the reviewer saw, "reviewer": name, "edited_drafts": [...] (edit only)}."""
    kind = decision.get("decision")
    reviewer = str(decision.get("reviewer") or "reviewer")
    current = state["action_hash"]
    if kind == "approve":
        if decision.get("payload_hash") != current:  # reviewer approved an older version of the payload
            return {"decision": "stale", "approval": None,
                    "events": [_event("approval_refused", reason="approved hash does not match current payload",
                                      seen=decision.get("payload_hash"), current=current)]}
        token = approval.issue_token(state["action"], reviewer)
        return {"decision": "approve", "approval": token,
                "plan": _mark(state["plan"], "human_approval", "done", f"approved by {reviewer}"),
                "events": [_event("approved", payload_hash=current, reviewer=reviewer)]}
    if kind == "edit":
        drafts = decision.get("edited_drafts") or state["drafts"]
        new_payload = {**state["action"], "drafts": drafts}
        return {"decision": "edit", "drafts": drafts, "approval": None, "issues": [],
                "events": [_event("edited", old_hash=current, new_hash=approval.payload_hash(new_payload),
                                  note="edit invalidates any earlier approval; content is re-checked")]}
    return {"decision": "reject", "approval": None,
            "plan": _mark(state["plan"], "human_approval", "failed", f"rejected by {reviewer}"),
            "events": [_event("rejected", reviewer=reviewer, reason=decision.get("reason", ""))]}


def route_after_approval(state: CampaignState) -> str:
    return {"approve": "publish", "edit": "critic", "stale": "human_approval"}.get(state.get("decision"), "finish")


# ---------------------------------------------------------------- 8. publisher (the only write tool)

def publish(state: CampaignState) -> dict:
    ok, reason = approval.verify_token(state.get("approval"), state["action"])  # checked again right before writing
    if not ok:
        return {"published": None, "plan": _mark(state["plan"], "publish", "failed", reason),
                "events": [_event("publish_refused", reason=reason)]}
    result, usage = call_tool("publisher", "publish_post", state["usage"], state["run_id"],
                              run_id=state["run_id"], payload=state["action"], approval_token=state["approval"])
    status = "done" if result["ok"] else "failed"
    if result["ok"] and memory.enabled():
        memory.remember_episode(state["brief"], state["action"], result["data"])  # only approved, published work
    return {"published": result.get("data"), "usage": usage,
            "plan": _mark(state["plan"], "publish", status, result.get("error", "mock portal")),
            "events": [_event("published" if result["ok"] else "publish_failed", result=result)]}


# ---------------------------------------------------------------- 9. output guardrail + reply

def finish(state: CampaignState) -> dict:
    if state.get("blocked"):
        return {"reply": state.get("reply", "Request blocked.")}
    lines = [f"Plan v{state['plan']['version']}: " + ", ".join(f"{s['name']}={s['status']}" for s in state["plan"]["steps"])]
    lines += [f"Replan: {r}" for r in state["plan"].get("replans", [])]
    if state.get("issues"):
        lines.append("Stopped: the critic still found problems after the allowed rewrites: " + "; ".join(state["issues"]))
    for d in state.get("drafts", []):
        cites = ", ".join(sorted({c.get("passage_id", "?") for c in d.get("claims", [])})) or "no claims"
        lines.append(f"--- {d.get('channel')} (sources: {cites})\n{d.get('text')}")
    if state.get("published"):
        lines.append(f"Published to the mock portal: {state['published']}")
    elif state.get("decision") == "reject":
        lines.append("Rejected by the reviewer. Nothing was published.")
    reply = scrub("\n".join(lines))
    hits = guards.check_reply(reply)["hits"]
    if hits:
        reply += f"\n[Output guardrail: flagged phrases {hits}; do not use without review.]"
    return {"reply": reply}
