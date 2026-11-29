"""Runs the LangGraph graph for the web app in background threads and keeps a live event list per run, which
the API streams to the browser (Server-Sent Events). State itself lives in the SQLite checkpointer, so a run
survives a server restart and can be resumed or approved later."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid

from . import x7_metrics as metrics
from .x6_hooks import new_usage, scrub
from .x_config import DATA_DIR, load_config

RUNS_DB = DATA_DIR / "runs.db"


def _summary(node: str, update: dict) -> list[dict]:
    """Turn one node update into small, safe events for the browser."""
    out = []
    for e in update.get("events", []) or []:
        out.append({"type": e.get("type", "event"), "node": node, **{k: v for k, v in e.items() if k != "type"}})
    if "plan" in update:
        out.append({"type": "plan_update", "node": node, "plan": update["plan"]})
    if node in ("researcher", "workflow_retrieve", "single_agent") and "evidence" in update:
        out.append({"type": "evidence_list", "node": node,
                    "passages": [{"id": p["id"], "text": p["text"][:160], "source": p.get("source"),
                                  "date": p.get("date")} for p in update["evidence"]]})
    if "drafts" in update and update["drafts"]:
        out.append({"type": "drafts", "node": node, "drafts": update["drafts"]})
    if update.get("reply"):
        out.append({"type": "reply", "node": node, "reply": update["reply"]})
    if not out:
        out.append({"type": "step", "node": node})
    return [scrub(o) for o in out]


class RunManager:
    def __init__(self, graphs: dict):
        self.graphs = graphs  # architecture -> compiled graph (all share one checkpointer)
        self.events: dict[str, list[dict]] = {}
        self.locks: dict[str, threading.Lock] = {}
        RUNS_DB.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, brief TEXT, architecture TEXT, "
                      "status TEXT, created REAL, updated REAL, cost REAL DEFAULT 0, user TEXT DEFAULT '')")

    def _db(self) -> sqlite3.Connection:
        return sqlite3.connect(RUNS_DB)

    def _status(self, run_id: str, status: str, cost: float | None = None) -> None:
        with self._db() as c:
            if cost is None:
                c.execute("UPDATE runs SET status = ?, updated = ? WHERE id = ?", (status, time.time(), run_id))
            else:
                c.execute("UPDATE runs SET status = ?, updated = ?, cost = ? WHERE id = ?",
                          (status, time.time(), cost, run_id))
        with self._db() as c:
            n = c.execute("SELECT COUNT(*) FROM runs WHERE status = 'waiting_approval'").fetchone()[0]
        metrics.waiting(n)

    def _push(self, run_id: str, event: dict) -> None:
        events = self.events.setdefault(run_id, [])
        events.append({"seq": len(events), "ts": round(time.time(), 3), **event})

    def _graph(self, run_id: str):
        with self._db() as c:
            row = c.execute("SELECT architecture FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self.graphs[row[0] if row else "team"]

    def _drive(self, run_id: str, graph_input, started: float) -> None:
        graph = self._graph(run_id)
        config = {"configurable": {"thread_id": run_id}, "recursion_limit": 40}
        try:
            with self.locks.setdefault(run_id, threading.Lock()):
                for chunk in graph.stream(graph_input, config, stream_mode="updates"):
                    for node, update in chunk.items():
                        if node == "__interrupt__":
                            for item in update:
                                self._push(run_id, {"type": "approval_required", "node": "human_approval",
                                                    **scrub(item.value)})
                        elif isinstance(update, dict):
                            for event in _summary(node, update):
                                self._push(run_id, event)
            state = graph.get_state(config).values
            pending = self.pending(run_id)
            if pending:
                status = "waiting_approval"
            elif state.get("blocked"):
                status = "blocked"
            elif state.get("published"):
                status = "published"
            elif state.get("decision") == "reject":
                status = "rejected"
            else:
                status = "stopped"
            self._status(run_id, status, (state.get("usage") or {}).get("cost_usd", 0.0))
            if status != "waiting_approval":
                metrics.observe_run(state, time.time() - started, status)
            self._push(run_id, {"type": "status", "status": status})
        except Exception as error:  # crashes are visible to the user and counted
            metrics.error("graph")
            self._status(run_id, "error")
            self._push(run_id, {"type": "error", "message": f"{type(error).__name__}: {error}"})

    # ---------------------------------------------------------------- public API used by x7_app

    def start(self, brief: dict, architecture: str | None = None, user: str = "") -> str:
        architecture = architecture or load_config().get("architecture", "team")
        run_id = uuid.uuid4().hex[:12]
        with self._db() as c:
            c.execute("INSERT INTO runs (id, brief, architecture, status, created, updated, user) VALUES "
                      "(?, ?, ?, 'running', ?, ?, ?)", (run_id, json.dumps(brief, ensure_ascii=False), architecture,
                                                        time.time(), time.time(), user))
        self._push(run_id, {"type": "status", "status": "running"})
        graph_input = {"brief": brief, "run_id": run_id, "usage": new_usage(), "handoffs": [], "events": [],
                       "architecture": architecture, "lessons_text": "(none yet)"}
        threading.Thread(target=self._drive, args=(run_id, graph_input, time.time()), daemon=True).start()
        return run_id

    def decide(self, run_id: str, decision: dict) -> None:
        from langgraph.types import Command
        metrics.decision(decision.get("decision", "?"))
        self._status(run_id, "running")
        self._push(run_id, {"type": "decision", "decision": decision.get("decision"),
                            "reviewer": decision.get("reviewer")})
        threading.Thread(target=self._drive, args=(run_id, Command(resume=decision), time.time()), daemon=True).start()

    def pending(self, run_id: str) -> dict | None:
        snapshot = self._graph(run_id).get_state({"configurable": {"thread_id": run_id}})
        for task in snapshot.tasks:
            for item in getattr(task, "interrupts", ()):
                return item.value
        return None

    def snapshot(self, run_id: str) -> dict:
        values = self._graph(run_id).get_state({"configurable": {"thread_id": run_id}}).values
        keep = ("brief", "plan", "mode", "drafts", "issues", "action_hash", "decision", "published", "reply",
                "usage", "architecture", "blocked", "block_reason")
        return scrub({**{k: values.get(k) for k in keep}, "pending_approval": self.pending(run_id),
                      "evidence": [{"id": e["id"], "text": e["text"][:200], "source": e.get("source")}
                                   for e in values.get("evidence", []) or []]})

    def events_since(self, run_id: str, seq: int) -> list[dict]:
        return self.events.get(run_id, [])[seq:]

    def list_runs(self, limit: int = 30) -> list[dict]:
        with self._db() as c:
            rows = c.execute("SELECT id, brief, architecture, status, created, cost FROM runs ORDER BY created DESC "
                             "LIMIT ?", (limit,)).fetchall()
        return [{"id": r[0], "brief": json.loads(r[1]), "architecture": r[2], "status": r[3], "created": r[4],
                 "cost": r[5]} for r in rows]
