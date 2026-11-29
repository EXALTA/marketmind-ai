"""Run one campaign without a person, for evaluation and experiments.

run_case() uses the real LangGraph graph (x4_graph) when LangGraph is installed; otherwise it runs the same
nodes in the same order with the same routing (used in tests and CI without LangGraph).
The approval step is answered by an evaluation reviewer policy:
    "approve_if_clean" (default) - approve the exact payload hash when the critic found no issues
    "reject"                     - always reject
or a list of decision functions (tests).
"""

from __future__ import annotations

import time
import uuid
from typing import Callable

from . import x4_nodes as nodes

MIDDLE = {"team": ("researcher", "strategist", "copywriter"), "single": ("single_agent",),
          "workflow": ("workflow_retrieve", "workflow_write")}


def approve_if_clean(state: dict) -> dict:
    if state.get("issues"):
        return {"decision": "reject", "reviewer": "eval", "reason": "critic issues"}
    return {"decision": "approve", "payload_hash": state["action_hash"], "reviewer": "eval"}


def _run_nodes(brief: dict, decide: Callable[[dict], dict] | list, architecture: str, thread_id: str,
               lessons_text: str) -> dict:
    state = {"brief": brief, "handoffs": [], "events": [], "architecture": architecture, "run_id": thread_id,
             "lessons_text": lessons_text}
    decisions = list(decide) if isinstance(decide, list) else None

    def apply(update):
        for k, v in update.items():
            state[k] = state.get(k, []) + v if k in ("handoffs", "events") else v

    apply(nodes.input_guard(state))
    if state["blocked"]:
        apply(nodes.finish(state))
        return state
    for name in ("planner", *MIDDLE[architecture]):
        apply(getattr(nodes, name)(state))
    step, guard = "critic", 0
    while step != "end" and guard < 30:
        guard += 1
        if step == "critic":
            apply(nodes.critic(state)); step = nodes.route_after_critic(state)
        elif step in ("copywriter", "single_agent", "workflow_write"):
            apply(getattr(nodes, step)(state)); step = "critic"
        elif step == "prepare_action":
            apply(nodes.prepare_action(state)); step = "human_approval"
        elif step == "human_approval":
            d = decisions.pop(0)(state) if decisions is not None else decide(state)
            apply(nodes.apply_decision(state, d)); step = nodes.route_after_approval(state)
        elif step == "publish":
            apply(nodes.publish(state)); step = "finish"
        elif step == "finish":
            apply(nodes.finish(state)); step = "end"
    return state


def _run_graph(brief: dict, decide, architecture: str, thread_id: str, lessons_text: str) -> dict:
    from .x4_graph import build_graph, decide as graph_decide, pending_approval, start_run
    from langgraph.checkpoint.memory import InMemorySaver
    graph = build_graph(InMemorySaver(), architecture)
    _, state = start_run(graph, brief, thread_id, architecture=architecture, lessons_text=lessons_text)
    decisions = list(decide) if isinstance(decide, list) else None
    for _ in range(5):
        pending = pending_approval(graph, thread_id)
        if not pending:
            break
        snapshot = graph.get_state({"configurable": {"thread_id": thread_id}}).values
        d = decisions.pop(0)(snapshot) if decisions is not None else decide(snapshot)
        state = graph_decide(graph, thread_id, d)
    return state


def run_case(brief: dict, decide: Callable[[dict], dict] | list = approve_if_clean, architecture: str = "team",
             thread_id: str | None = None, lessons_text: str = "(none yet)", use_graph: bool | None = None) -> dict:
    thread_id = thread_id or uuid.uuid4().hex[:12]
    if use_graph is None:
        try:
            import langgraph  # noqa: F401
            use_graph = True
        except ImportError:
            use_graph = False
    started = time.time()
    runner = _run_graph if use_graph else _run_nodes
    state = runner(brief, decide, architecture, thread_id, lessons_text)
    state["latency_s"] = round(time.time() - started, 3)
    state["runner"] = "langgraph" if use_graph else "nodes"
    return state
