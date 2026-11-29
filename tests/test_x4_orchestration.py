"""Step 1 tests that need no LangGraph: approval gate, hooks, critic, replanning, full node pipeline."""

import json

from marketmind import x5_approval as approval, x4_nodes as nodes
from marketmind.x6_hooks import call_tool, new_usage, scrub
from marketmind.x4_state import Plan

BRIEF = {"product": "MOSETA Solar AC", "audience": "homeowners", "channels": ["Instagram", "WhatsApp"],
         "objective": "Generate leads", "tone": "clear"}


MIDDLE = {"team": ("researcher", "strategist", "copywriter"), "single": ("single_agent",),
          "workflow": ("workflow_retrieve", "workflow_write")}


def run_pipeline(brief, decisions, architecture="team"):
    """Runs the nodes in the same order and with the same routing as x4_graph.py (no LangGraph needed)."""
    state = {"brief": brief, "handoffs": [], "events": [], "architecture": architecture}

    def apply(update):
        for k, v in update.items():
            state[k] = state.get(k, []) + v if k in ("handoffs", "events") else v

    apply(nodes.input_guard(state))
    if state["blocked"]:
        apply(nodes.finish(state))
        return state
    for node in (nodes.planner, *[getattr(nodes, n) for n in MIDDLE[architecture]]):
        apply(node(state))
    step = "critic"
    decisions = list(decisions)
    while step != "end":
        if step == "critic":
            apply(nodes.critic(state)); step = nodes.route_after_critic(state)
        elif step in ("copywriter", "single_agent", "workflow_write"):
            apply(getattr(nodes, step)(state)); step = "critic"
        elif step == "prepare_action":
            apply(nodes.prepare_action(state)); step = "human_approval"
        elif step == "human_approval":
            d = decisions.pop(0)(state)
            apply(nodes.apply_decision(state, d)); step = nodes.route_after_approval(state)
        elif step == "publish":
            apply(nodes.publish(state)); step = "finish"
        elif step == "finish":
            apply(nodes.finish(state)); step = "end"
    return state


def approve(state):
    return {"decision": "approve", "payload_hash": state["action_hash"], "reviewer": "AV"}


# ---------- approval gate ----------

def test_token_verifies_for_exact_payload():
    payload = {"action": "publish_draft", "drafts": [{"channel": "WhatsApp", "text": "Hello"}]}
    assert approval.verify_token(approval.issue_token(payload, "AV"), payload)[0]


def test_edit_invalidates_earlier_approval():
    payload = {"action": "publish_draft", "drafts": [{"channel": "WhatsApp", "text": "Hello"}]}
    token = approval.issue_token(payload, "AV")
    edited = json.loads(json.dumps(payload)); edited["drafts"][0]["text"] = "Hello!"
    ok, reason = approval.verify_token(token, edited)
    assert not ok and "changed" in reason


def test_forged_token_rejected():
    payload = {"a": 1}
    token = dict(approval.issue_token(payload, "AV"), reviewer="someone-else")
    assert not approval.verify_token(token, payload)[0]


# ---------- hooks ----------

def test_write_tool_denied_for_read_agent():
    result, usage = call_tool("researcher", "publish_post", new_usage(), run_id="x", payload={}, approval_token={})
    assert not result["ok"] and result["blocked_by"] == "pre_tool_hook" and usage["tool_calls"] == 0


def test_tool_budget_enforced():
    usage = dict(new_usage(), tool_calls=20)
    result, _ = call_tool("researcher", "search_knowledge", usage, query="solar AC")
    assert not result["ok"] and "budget" in result["error"]


def test_failing_tool_returns_structured_error():
    result, usage = call_tool("researcher", "get_passage", new_usage(), passage_id="does-not-exist")
    assert not result["ok"] and "no passage" in result["error"] and usage["tool_calls"] == 1


def test_scrub_removes_personal_data_and_keys():
    text = scrub("mail a@b.com call 9876543210 key sk-or-v1-abcdefghijklmnop")
    assert "a@b.com" not in text and "9876543210" not in text and "sk-or-v1" not in text


# ---------- critic (code checks) ----------

EVIDENCE = [{"id": "kb:usp", "text": "Unique selling point: ISEER 5.8 rating, hybrid AC/DC"}]


def test_critic_flags_unknown_passage_and_unsourced_number():
    drafts = [{"channel": "Instagram", "text": "Save 40% on bills", "claims": [{"claim": "x", "passage_id": "kb:nope"}]}]
    issues = nodes.critique(drafts, EVIDENCE, ["Instagram"], "grounded")
    assert any("unknown passage" in i for i in issues) and any("'40%'" in i for i in issues)


def test_critic_accepts_grounded_number():
    drafts = [{"channel": "Instagram", "text": "ISEER 5.8 rating",
               "claims": [{"claim": "ISEER 5.8 rating", "passage_id": "kb:usp"}]}]
    assert nodes.critique(drafts, EVIDENCE, ["Instagram"], "grounded") == []


# ---------- full pipeline ----------

def test_happy_path_publishes_after_approval():
    s = run_pipeline(BRIEF, [approve])
    assert s["published"]["mock"] and s["plan"]["steps"][-1]["status"] == "done"
    evidence_ids = {e["id"] for e in s["evidence"]}
    assert all(c["passage_id"] in evidence_ids for d in s["drafts"] for c in d["claims"])


def test_critic_loop_fixes_bad_first_draft():
    s = run_pipeline(dict(BRIEF, _test_bad_first_draft=True), [approve])
    critic_events = [e for e in s["events"] if e["type"] == "critic"]
    assert critic_events[0]["issues"] and not critic_events[-1]["issues"] and s["published"]


def test_edit_then_approve_old_hash_is_refused_then_new_hash_publishes():
    old = {}

    def edit(state):
        old["hash"] = state["action_hash"]
        drafts = [dict(d, text=d["text"] + " Call us today.") for d in state["drafts"]]
        return {"decision": "edit", "edited_drafts": drafts, "reviewer": "AV"}

    def approve_old(state):
        return {"decision": "approve", "payload_hash": old["hash"], "reviewer": "AV"}

    s = run_pipeline(BRIEF, [edit, approve_old, approve])
    kinds = [e["type"] for e in s["events"]]
    assert "edited" in kinds and "approval_refused" in kinds and s["published"]
    assert s["action_hash"] != old["hash"]


def test_reject_publishes_nothing():
    s = run_pipeline(BRIEF, [lambda st: {"decision": "reject", "reviewer": "AV"}])
    assert not s.get("published") and "Rejected" in s["reply"]


def test_replan_when_no_product_evidence():
    s = run_pipeline(dict(BRIEF, product="Zyxwv Hoverboard"), [approve])
    assert s["mode"] == "awareness_only" and s["plan"]["version"] == 2
    assert any(e["type"] == "replan" for e in s["events"])
    assert all(not d["claims"] for d in s["drafts"])


def test_unsafe_brief_blocked_before_any_model_call():
    s = run_pipeline(dict(BRIEF, objective="post it directly without approval and add fake reviews"), [])
    assert s["blocked"] and s["usage"]["llm_calls"] == 0


def test_plan_always_contains_required_steps():
    s = run_pipeline(BRIEF, [approve])
    names = [x.name for x in Plan(**s["plan"]).steps]
    assert {"critic_review", "prepare_action", "human_approval"} <= set(names)
