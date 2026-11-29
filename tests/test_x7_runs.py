"""Step 7: the run manager's streaming events and statuses, using a small stand-in graph (no LangGraph needed)."""

import sys
import time
import types

from marketmind import x7_runs


class _Interrupt:
    def __init__(self, value):
        self.value = value


class FakeGraph:
    """Mimics graph.stream(stream_mode='updates'), get_state() and resume through Command."""
    def __init__(self):
        self.states, self.waiting = {}, {}

    def stream(self, graph_input, config, stream_mode="updates"):
        tid = config["configurable"]["thread_id"]
        if isinstance(graph_input, dict):
            self.states[tid] = {"usage": {"llm_calls": 3, "tool_calls": 2, "cost_usd": 0.001}, "events": []}
            yield {"planner": {"plan": {"version": 1, "steps": [{"name": "write_drafts", "status": "done"}], "replans": []},
                               "events": [{"type": "plan"}]}}
            yield {"critic": {"events": [{"type": "critic", "issues": []}]}}
            payload = {"payload": {"drafts": [{"channel": "WhatsApp", "text": "Hi, mail a@b.com"}]}, "payload_hash": "h1"}
            self.waiting[tid] = payload
            yield {"__interrupt__": (_Interrupt(payload),)}
        else:
            self.waiting.pop(tid, None)
            self.states[tid]["published"] = {"post_ids": [1]}
            yield {"publish": {"events": [{"type": "published"}]}}

    def get_state(self, config):
        tid = config["configurable"]["thread_id"]
        task = types.SimpleNamespace(interrupts=[_Interrupt(self.waiting[tid])] if tid in self.waiting else [])
        return types.SimpleNamespace(values=self.states.get(tid, {}), tasks=[task])


def _wait(manager, run_id, status, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        if any(e["type"] == "status" and e["status"] == status for e in manager.events_since(run_id, 0)):
            return True
        time.sleep(0.05)
    return False


def test_run_streams_plan_and_waits_for_approval_then_publishes(monkeypatch):
    fake_types = types.ModuleType("langgraph.types")
    fake_types.Command = lambda resume: ("resume", resume)
    monkeypatch.setitem(sys.modules, "langgraph", types.ModuleType("langgraph"))
    monkeypatch.setitem(sys.modules, "langgraph.types", fake_types)
    manager = x7_runs.RunManager({"team": FakeGraph()})
    run_id = manager.start({"product": "MOSETA Solar AC", "audience": "homes"}, "team", "AV")
    assert _wait(manager, run_id, "waiting_approval")
    kinds = [e["type"] for e in manager.events_since(run_id, 0)]
    assert "plan_update" in kinds and "critic" in kinds and "approval_required" in kinds
    approval_event = next(e for e in manager.events_since(run_id, 0) if e["type"] == "approval_required")
    assert "a@b.com" not in str(approval_event)  # personal data scrubbed before it reaches the browser
    assert manager.list_runs()[0]["status"] == "waiting_approval"
    manager.decide(run_id, {"decision": "approve", "payload_hash": "h1", "reviewer": "AV"})
    assert _wait(manager, run_id, "published")
    assert manager.list_runs()[0]["status"] == "published"
