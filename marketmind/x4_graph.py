"""LangGraph wiring: typed state, conditional edges, critic self-correction loop, approval interrupt,
SQLite checkpointer (so a run can be stopped mid-way and resumed with the same thread id).

    input_guard -> planner -> researcher -> strategist -> copywriter -> critic
        critic --(issues, rounds left)--> copywriter          (self-correction loop)
        critic --(clean)--> prepare_action -> human_approval   (interrupt: approve / edit / reject)
        human_approval --approve--> publish -> finish
        human_approval --edit--> critic                        (edited text is re-checked; old approval invalid)
        human_approval --reject--> finish
"""

from __future__ import annotations

import os
import sqlite3
import uuid

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import x4_nodes as nodes
from .x_config import DATA_DIR, load_config
from .x6_hooks import new_usage
from .x4_state import Brief, CampaignState

CHECKPOINT_DB = DATA_DIR / "checkpoints.sqlite"


def _crashable(name, fn):  # MARKETMIND_CRASH_AT=<node> simulates a crash before that node (resume demo)
    def wrapped(state):
        if os.getenv("MARKETMIND_CRASH_AT") == name:
            raise SystemExit(f"Simulated crash before node '{name}'. Run resume to continue.")
        return fn(state)
    wrapped.__name__ = name
    return wrapped


def human_approval(state: CampaignState) -> dict:  # pauses the graph and shows the exact payload
    decision = interrupt({"payload": state["action"], "payload_hash": state["action_hash"],
                          "options": ["approve", "edit", "reject"],
                          "note": "Approval is tied to this exact payload hash."})
    return nodes.apply_decision(state, decision)


def build_graph(checkpointer=None, architecture: str | None = None):
    """architecture: team (default) | single | workflow - the three configurations of experiment E1."""
    architecture = architecture or load_config().get("architecture", "team")
    writer = nodes.WRITER_NODE[architecture]
    middle = {"team": [("researcher", nodes.researcher), ("strategist", nodes.strategist),
                       ("copywriter", nodes.copywriter)],
              "single": [("single_agent", nodes.single_agent)],
              "workflow": [("workflow_retrieve", nodes.workflow_retrieve), ("workflow_write", nodes.workflow_write)]}[architecture]
    g = StateGraph(CampaignState)
    for name, fn in [("input_guard", nodes.input_guard), ("planner", nodes.planner), *middle,
                     ("critic", nodes.critic), ("prepare_action", nodes.prepare_action),
                     ("human_approval", human_approval), ("publish", nodes.publish), ("finish", nodes.finish)]:
        g.add_node(name, _crashable(name, fn))
    g.add_edge(START, "input_guard")
    g.add_conditional_edges("input_guard", lambda s: "finish" if s.get("blocked") else "planner",
                            {"finish": "finish", "planner": "planner"})
    chain = ["planner"] + [name for name, _ in middle] + ["critic"]
    for a, b in zip(chain, chain[1:]):
        g.add_edge(a, b)
    g.add_conditional_edges("critic", nodes.route_after_critic,
                            {writer: writer, "prepare_action": "prepare_action", "finish": "finish"})
    g.add_edge("prepare_action", "human_approval")
    g.add_conditional_edges("human_approval", nodes.route_after_approval,
                            {"publish": "publish", "critic": "critic", "human_approval": "human_approval",
                             "finish": "finish"})
    g.add_edge("publish", "finish")
    g.add_edge("finish", END)
    return g.compile(checkpointer=checkpointer)


def open_checkpointer(path=CHECKPOINT_DB) -> SqliteSaver:  # persistent checkpointer shared by CLI and API
    path.parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(str(path), check_same_thread=False))


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": 40}


def pending_approval(graph, thread_id: str) -> dict | None:  # the payload waiting for a human, if any
    snapshot = graph.get_state(_config(thread_id))
    for task in snapshot.tasks:
        for item in getattr(task, "interrupts", ()):
            return item.value
    return None


def start_run(graph, brief: dict, thread_id: str | None = None, architecture: str | None = None,
              lessons_text: str = "(none yet)") -> tuple[str, dict]:
    thread_id = thread_id or uuid.uuid4().hex[:12]
    Brief(**{k: v for k, v in brief.items() if not k.startswith("_")})  # validate the form input
    graph.invoke({"brief": brief, "run_id": thread_id, "usage": new_usage(), "handoffs": [], "events": [],
                  "architecture": architecture or load_config().get("architecture", "team"),
                  "lessons_text": lessons_text}, _config(thread_id))
    return thread_id, graph.get_state(_config(thread_id)).values


def resume_run(graph, thread_id: str) -> dict:  # continue after a crash: invoke with no new input
    graph.invoke(None, _config(thread_id))
    return graph.get_state(_config(thread_id)).values


def decide(graph, thread_id: str, decision: dict) -> dict:  # human answer to the approval interrupt
    graph.invoke(Command(resume=decision), _config(thread_id))
    return graph.get_state(_config(thread_id)).values


def mermaid(graph) -> str:  # graph diagram for the report (paste into mermaid.live)
    return graph.get_graph().draw_mermaid()
