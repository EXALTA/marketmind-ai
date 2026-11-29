"""Step 1 LangGraph tests: interrupt/resume at the approval gate and crash/resume with the checkpointer.
Skipped automatically if langgraph is not installed."""

import os

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("langgraph.checkpoint.sqlite")

from marketmind.x4_graph import build_graph, decide, open_checkpointer, pending_approval, resume_run, start_run
from marketmind.x_config import DATA_DIR

BRIEF = {"product": "MOSETA Solar AC", "audience": "homeowners", "channels": ["WhatsApp"], "objective": "leads"}


def test_graph_pauses_at_approval_and_publishes_after_approve(tmp_path):
    g = build_graph(open_checkpointer(tmp_path / "cp.sqlite"))
    thread, _ = start_run(g, BRIEF)
    pending = pending_approval(g, thread)
    assert pending and pending["payload"]["action"] == "publish_draft"
    state = decide(g, thread, {"decision": "approve", "payload_hash": pending["payload_hash"], "reviewer": "AV"})
    assert state["published"]["mock"]


def test_edit_invalidates_then_new_approval(tmp_path):
    g = build_graph(open_checkpointer(tmp_path / "cp.sqlite"))
    thread, _ = start_run(g, BRIEF)
    first = pending_approval(g, thread)
    drafts = [dict(d, text=d["text"] + " Reply YES for a call.") for d in first["payload"]["drafts"]]
    decide(g, thread, {"decision": "edit", "edited_drafts": drafts, "reviewer": "AV"})
    second = pending_approval(g, thread)
    assert second["payload_hash"] != first["payload_hash"]
    decide(g, thread, {"decision": "approve", "payload_hash": first["payload_hash"], "reviewer": "AV"})  # stale
    assert pending_approval(g, thread)["payload_hash"] == second["payload_hash"]  # still waiting
    state = decide(g, thread, {"decision": "approve", "payload_hash": second["payload_hash"], "reviewer": "AV"})
    assert state["published"]


def test_crash_and_resume(tmp_path, monkeypatch):
    path = tmp_path / "cp.sqlite"
    monkeypatch.setenv("MARKETMIND_CRASH_AT", "copywriter")
    g = build_graph(open_checkpointer(path))
    with pytest.raises(SystemExit):
        start_run(g, BRIEF, "crash1")
    monkeypatch.delenv("MARKETMIND_CRASH_AT")
    g2 = build_graph(open_checkpointer(path))  # new process, same database
    state = g2.get_state({"configurable": {"thread_id": "crash1"}}).values
    assert state.get("strategy") and not state.get("drafts")  # stopped after strategist
    resume_run(g2, "crash1")
    assert pending_approval(g2, "crash1")  # continued to the approval gate


@pytest.mark.parametrize("architecture", ["single", "workflow"])
def test_baseline_graphs_reach_the_same_approval_gate(tmp_path, architecture):
    g = build_graph(open_checkpointer(tmp_path / "cp.sqlite"), architecture)
    thread, _ = start_run(g, BRIEF, architecture=architecture)
    pending = pending_approval(g, thread)
    assert pending and pending["payload"]["drafts"]
