"""Graph nodes. Each node is a plain function: state in, partial state update out.

Model decides: plan wording, strategy, draft text.
Code decides: plan validation, replanning, every critic check, the payload hash, approval validity,
budgets and permissions. People decide: approve / edit / reject.
"""

from __future__ import annotations

import json
import re
import uuid

import guardrails as rules  # project-root guardrails (step 5 adds more layers)

from . import x5_approval as approval, x5_outbox as outbox
from .x_config import load_config
from .x6_hooks import call_tool, new_usage, scrub, trace
from .x_llm import BudgetExceeded, LLMError, chat_json
from .x3_retrieval import search, tokenize
from .x4_state import Brief, CampaignState, Handoff, Plan, PlanStep

ALLOWED_STEPS = ["retrieve_evidence", "write_strategy", "write_drafts", "critic_review", "prepare_action",
                 "human_approval", "publish"]
REQUIRED_STEPS = {"critic_review", "prepare_action", "human_approval"}
NUMBER = re.compile(r"\d+(?:[.,]\d+)?\s?%?")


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
    result = rules.check_input(brief.model_dump_json())
    run_id = state.get("run_id") or uuid.uuid4().hex[:12]
    update = {"run_id": run_id, "usage": state.get("usage") or new_usage(), "critic_rounds": 0, "issues": []}
    if not result["allowed"]:
        reason = ", ".join(result["risk_categories"] or result["injection_patterns"])
        update.update(blocked=True, block_reason=reason,
                      reply=f"Request blocked by the input guardrail ({reason}). Please rephrase without that request.",
                      events=[_event("blocked", reason=reason)])
    else:
        update.update(blocked=False, events=[_event("input_ok")])
    trace({"type": "node", "node": "input_guard", "blocked": update["blocked"]}, run_id)
    return update


# ---------------------------------------------------------------- 2. planner (model proposes, code validates)

def planner(state: CampaignState) -> dict:
    brief = Brief(**state["brief"])
    try:
        proposal, usage = chat_json("planner", state["usage"], {"brief": brief.model_dump()}, state["run_id"],
                                    brief=brief.model_dump_json())
        names = [s.get("name") for s in proposal.get("steps", []) if s.get("name") in ALLOWED_STEPS]
        goals = {s.get("name"): s.get("goal", "") for s in proposal.get("steps", [])}
    except (LLMError, BudgetExceeded, ValueError) as error:  # fall back to the fixed plan
        names, goals, usage = [], {}, state["usage"]
        trace({"type": "planner_fallback", "error": str(error)}, state["run_id"])
    names = [n for n in ALLOWED_STEPS if n in set(names) | REQUIRED_STEPS | {"retrieve_evidence", "write_drafts"}]
    plan = Plan(steps=[PlanStep(name=n, goal=goals.get(n, "")) for n in names])
    return {"plan": plan.model_dump(), "usage": usage, "mode": "grounded",
            "events": [_event("plan", plan=plan.model_dump())]}


# ---------------------------------------------------------------- 3. researcher (read tool only) + replanning

def researcher(state: CampaignState) -> dict:
    brief = Brief(**state["brief"])
    usage, plan, run_id = state["usage"], state["plan"], state["run_id"]
    queries = [f"{brief.product} {brief.audience} {brief.objective}", f"{brief.product} benefits"]
    found: dict[str, dict] = {}
    for q in queries:
        result, usage = call_tool("researcher", "search_knowledge", search, usage, run_id, query=q, top_k=5)
        for passage in (result.get("data") or []):
            found.setdefault(passage["id"], passage)
    evidence = sorted(found.values(), key=lambda p: p["score"], reverse=True)[:6]
    product_words = set(tokenize(brief.product))
    about_product = [e for e in evidence if product_words & set(tokenize(e["text"]))]
    events = []
    mode = "grounded"
    if not about_product:  # the tool result contradicts the plan's assumption that product evidence exists
        retry, usage = call_tool("researcher", "search_knowledge", search, usage, run_id,
                                 query=brief.product, top_k=5)
        about_product = [e for e in (retry.get("data") or []) if product_words & set(tokenize(e["text"]))]
        if about_product:
            evidence = about_product
        else:
            mode = "awareness_only"
            plan = json.loads(json.dumps(plan))
            plan["version"] += 1
            reason = (f"No source passage mentions '{brief.product}'. Replanned: awareness-only drafts with "
                      f"no product claims; ask the user to add product sources in X1.")
            plan["replans"].append(reason)
            for s in plan["steps"]:
                if s["name"] == "write_drafts":
                    s["goal"] = "write awareness-only drafts with no product claims"
            events.append(_event("replan", reason=reason, plan_version=plan["version"]))
    plan = _mark(plan, "retrieve_evidence", "done" if mode == "grounded" else "failed",
                 f"{len(evidence)} passages" if mode == "grounded" else "no product evidence")
    handoff = Handoff(sender="researcher", receiver="strategist", purpose="evidence",
                      payload={"passage_ids": [e["id"] for e in evidence], "mode": mode})
    return {"evidence": evidence if mode == "grounded" else [], "mode": mode, "plan": plan, "usage": usage,
            "handoffs": [handoff.model_dump()], "events": events + [_event("evidence", count=len(evidence))]}


# ---------------------------------------------------------------- 4. strategist

def strategist(state: CampaignState) -> dict:
    brief, evidence = Brief(**state["brief"]), state.get("evidence", [])
    context = {"brief": brief.model_dump(), "evidence_list": evidence, "mode": state.get("mode")}
    strategy, usage = chat_json("strategist", state["usage"], context, state["run_id"],
                                brief=brief.model_dump_json() + f"\nmode: {state.get('mode')}",
                                evidence=_evidence_text(evidence), lessons="(none yet)")
    handoff = Handoff(sender="strategist", receiver="copywriter", purpose="strategy", payload=strategy)
    return {"strategy": strategy, "usage": usage, "plan": _mark(state["plan"], "write_strategy", "done"),
            "handoffs": [handoff.model_dump()]}


# ---------------------------------------------------------------- 5. copywriter

def copywriter(state: CampaignState) -> dict:
    brief, evidence = Brief(**state["brief"]), state.get("evidence", [])
    config = load_config()
    channels = [c for c in brief.channels if c in config["channels"]["allowed"]] or ["Instagram"]
    issues = state.get("issues", [])
    context = {"brief": brief.model_dump(), "product": brief.product, "evidence_list": evidence,
               "channels_list": channels, "mode": state.get("mode"), "issues_list": issues,
               "fake_bad_first_draft": state["brief"].get("_test_bad_first_draft", False)}
    result, usage = chat_json("copywriter", state["usage"], context, state["run_id"],
                              channels=", ".join(channels), brief=brief.model_dump_json(),
                              strategy=json.dumps(state.get("strategy", {}), ensure_ascii=False),
                              evidence=_evidence_text(evidence), issues="\n".join(issues) or "(none)",
                              limits=json.dumps(config["channels"]["max_chars"]))
    drafts = [d for d in result.get("drafts", []) if isinstance(d, dict)]
    return {"drafts": drafts, "usage": usage, "plan": _mark(state["plan"], "write_drafts", "done")}


# ---------------------------------------------------------------- 6. critic: checks written in code

def critique(drafts: list[dict], evidence: list[dict], channels: list[str], mode: str) -> list[str]:
    limits = load_config()["channels"]["max_chars"]
    by_id = {e["id"]: e["text"] for e in evidence}
    issues = []
    if not drafts:
        return ["No drafts were produced."]
    for d in drafts:
        ch, text, claims = d.get("channel", "?"), str(d.get("text", "")), d.get("claims") or []
        if ch not in channels:
            issues.append(f"[{ch}] channel was not requested (requested: {', '.join(channels)}).")
        if len(text) > limits.get(ch, 3000):
            issues.append(f"[{ch}] text is {len(text)} characters; limit is {limits.get(ch)}.")
        hits = rules.check_output(text)["claim_or_safety_hits"]
        if hits:
            issues.append(f"[{ch}] remove forbidden phrases: {', '.join(hits)}.")
        risky = rules.detect_risks(text)
        for category in ("unsupported_claim", "false_urgency", "unapproved_warranty", "fabricated_proof"):
            if category in risky:
                issues.append(f"[{ch}] {category.replace('_', ' ')}: '{risky[category][0]}'.")
        if mode == "awareness_only" and claims:
            issues.append(f"[{ch}] awareness-only mode: remove product claims (no source evidence).")
        cited_numbers = set()
        for c in claims:
            pid = c.get("passage_id")
            if pid not in by_id:
                issues.append(f"[{ch}] claim '{str(c.get('claim'))[:60]}' cites unknown passage '{pid}'.")
                continue
            for num in NUMBER.findall(str(c.get("claim", ""))):
                if num.strip() not in by_id[pid]:
                    issues.append(f"[{ch}] number '{num.strip()}' is not in passage {pid}.")
                cited_numbers.add(num.strip())
        for num in NUMBER.findall(text):
            n = num.strip()
            if n and n not in cited_numbers and not any(n in t for t in by_id.values()):
                issues.append(f"[{ch}] number '{n}' in the text has no source.")
    return sorted(set(issues))


def critic(state: CampaignState) -> dict:
    brief = Brief(**state["brief"])
    issues = critique(state.get("drafts", []), state.get("evidence", []), brief.channels, state.get("mode", "grounded"))
    rounds = state.get("critic_rounds", 0) + (1 if issues else 0)
    status = "done" if not issues else "failed"
    return {"issues": issues, "critic_rounds": rounds,
            "plan": _mark(state["plan"], "critic_review", status, f"{len(issues)} issues, round {rounds}"),
            "events": [_event("critic", issues=issues, round=rounds)]}


def route_after_critic(state: CampaignState) -> str:
    if not state.get("issues"):
        return "prepare_action"
    if state.get("critic_rounds", 0) <= load_config()["budgets"]["critic_max_rounds"]:
        return "copywriter"  # self-correction loop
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
    result, usage = call_tool("publisher", "publish_draft", outbox.publish, state["usage"], state["run_id"],
                              run_id=state["run_id"], payload=state["action"], token=state["approval"])
    status = "done" if result["ok"] else "failed"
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
    hits = rules.check_output(reply)["claim_or_safety_hits"]
    if hits:
        reply += f"\n[Output guardrail: flagged phrases {hits}; do not use without review.]"
    return {"reply": reply}
