"""ReAct loop used inside each specialist: think -> act (one tool) -> observe -> ... -> final answer.

The model answers in JSON:
    {"thought": "...", "action": "<tool name>", "args": {...}}     to use a tool
    {"thought": "...", "final": {...}}                              when done
Tool calls go through x6_hooks.call_tool (permission + budget before, trace after). A tool that is not in
this agent's list is refused with an observation, so the model can recover. Old observations are
shortened to keep the prompt small (short-term memory trimming, see x4_memory in step 4).
"""

from __future__ import annotations

import json

from . import x6_guardrails as guards
from .x6_hooks import call_tool
from .x_config import load_config
from .x_llm import BudgetExceeded, LLMError, chat_json
from .x_tools import schema_text

OBS_FULL_CHARS = 1200  # newest observation shown in full up to this size
OBS_OLD_CHARS = 240    # older observations are shortened to this size


def _short(value, limit: int) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + f"... [{len(text) - limit} chars trimmed]"


def scratchpad(steps: list[dict]) -> str:
    if not steps:
        return "(no steps yet)"
    lines = []
    for i, s in enumerate(steps, 1):
        limit = OBS_FULL_CHARS if i == len(steps) else OBS_OLD_CHARS
        lines.append(f"Step {i}: thought={s['thought']!r} action={s['action']} args={_short(s['args'], 200)}\n"
                     f"Observation {i}: {_short(s['observation'], limit)}")
    return "\n".join(lines)


def react(agent: str, tools: list[str], usage: dict, run_id: str, fake_context: dict,
          max_steps: int | None = None, **prompt_values: str) -> tuple[dict | None, dict, list[dict]]:
    """Returns (final_answer or None, usage, steps)."""
    max_steps = max_steps or int(load_config().get("react_max_steps", 4))
    steps: list[dict] = []
    for _ in range(max_steps):
        try:
            out, usage = chat_json(agent, usage, {**fake_context, "steps": steps}, run_id,
                                   tools=schema_text(tools), scratchpad=scratchpad(steps), **prompt_values)
        except (BudgetExceeded, LLMError) as error:
            steps.append({"thought": "", "action": "stop", "args": {}, "observation": {"ok": False, "error": str(error)}})
            return None, usage, steps
        if isinstance(out.get("final"), dict):
            return out["final"], usage, steps
        action, args = out.get("action"), out.get("args") or {}
        if action not in tools:
            observation = {"ok": False, "error": f"tool '{action}' is not available to {agent}; use one of {tools}"}
        else:
            observation, usage = call_tool(agent, action, usage, run_id, **args)
        observation, quarantined = guards.screen_observation(observation)  # injected instructions never reach the model
        steps.append({"thought": str(out.get("thought", ""))[:300], "action": action, "args": args,
                      "observation": observation, "quarantined": quarantined})
    return None, usage, steps


def observed_passages(steps: list[dict]) -> dict[str, dict]:  # passages the agent actually saw (it cannot invent ids)
    found: dict[str, dict] = {}
    for s in steps:
        data = (s.get("observation") or {}).get("data")
        items = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
        for p in items:
            if isinstance(p, dict) and "id" in p and "text" in p:
                found.setdefault(p["id"], {**p, "score": p.get("score", 0.0)})
    return found
