"""Pre-tool and post-tool hooks.

pre-tool : is this agent allowed to use this tool (read/write rule)? is there budget left?
post-tool: write a trace line with personal data scrubbed.
Every tool call in the graph goes through call_tool(), so these checks cannot be skipped.
Errors come back as structured results ({"ok": False, "error": ...}) instead of crashes.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from .x_config import DATA_DIR, load_config

TRACE_FILE = DATA_DIR / "traces.jsonl"

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?91[-\s]?)?[6-9]\d{9}(?!\d)")
_SECRET = re.compile(r"\b(sk-[A-Za-z0-9-]{10,}|sk-or-v1-[A-Za-z0-9]{10,})")


def _KEEP_EXACT(key: Any) -> bool:
    key = str(key)
    return key.endswith("_hash") or key in ("sha256", "run_id", "thread_id", "item_id", "case_id", "signature")


def scrub(value: Any) -> Any:  # remove emails, Indian phone numbers and API-key-like strings, recursively
    if isinstance(value, str):
        value = _SECRET.sub("[SECRET_REDACTED]", value)
        value = _EMAIL.sub("[EMAIL_REDACTED]", value)
        return _PHONE.sub("[PHONE_REDACTED]", value)
    if isinstance(value, dict):  # hashes and ids are never personal data, and must stay exact (approval checks)
        return {k: v if _KEEP_EXACT(k) else scrub(v) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v) for v in value]
    return value


def new_usage() -> dict:  # budget counters kept in the graph state (so they survive a crash and resume)
    return {"llm_calls": 0, "tool_calls": 0, "cost_usd": 0.0, "prompt_tokens": 0, "completion_tokens": 0}


def budget_problem(usage: dict, kind: str) -> str | None:  # returns a reason if the next call would break the budget
    budgets = load_config()["budgets"]
    if kind == "llm" and usage["llm_calls"] >= budgets["max_llm_calls"]:
        return f"LLM call budget reached ({budgets['max_llm_calls']})"
    if kind == "tool" and usage["tool_calls"] >= budgets["max_tool_calls"]:
        return f"tool call budget reached ({budgets['max_tool_calls']})"
    if usage["cost_usd"] >= budgets["max_cost_usd"]:
        return f"cost budget reached (${budgets['max_cost_usd']})"
    return None


def trace(event: dict, run_id: str = "") -> None:  # append one scrubbed event to data_output/traces.jsonl
    TRACE_FILE.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": round(time.time(), 3), "run_id": run_id, **scrub(event)}
    with TRACE_FILE.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def pre_tool(agent: str, tool: str, usage: dict) -> str | None:  # permission + budget check; None means allowed
    rule = load_config()["tools"].get(tool)
    if rule is None:
        return f"unknown tool '{tool}'"
    if agent not in rule["agents"]:
        return f"agent '{agent}' may not use {rule['access']} tool '{tool}'"
    return budget_problem(usage, "tool")


def call_tool(agent: str, tool: str, usage: dict, trace_id: str = "", **kwargs: Any) -> tuple[dict, dict]:
    """Run one tool through both hooks; returns (structured_result, new_usage)."""
    from .x_toolclient import get_client  # imported here to avoid a circular import
    usage = dict(usage)
    started = time.time()
    problem = pre_tool(agent, tool, usage)
    client = get_client()
    if problem:
        result = {"ok": False, "error": problem, "blocked_by": "pre_tool_hook"}
    else:
        usage["tool_calls"] += 1
        try:
            result = client.call(tool, kwargs)
        except Exception as error:  # a failing tool returns a structured error, never a crash
            result = {"ok": False, "error": f"{type(error).__name__}: {error}"}
    trace({"type": "tool", "agent": agent, "tool": tool, "backend": client.name,
           "args": {k: v for k, v in kwargs.items() if k != "approval_token"}, "ok": result.get("ok"),
           "error": result.get("error"), "ms": int((time.time() - started) * 1000)}, trace_id)
    return result, usage
