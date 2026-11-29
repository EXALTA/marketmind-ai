"""LLM client: OpenRouter (default), local Ollama, or a deterministic 'fake' provider for tests and CI.

Every call goes through chat_json(), which checks the LLM budget, records tokens/cost/latency in the
usage counters, writes a trace line, and parses the JSON reply.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Callable

import requests

from .x_config import build_prompt, load_config
from .x6_hooks import budget_problem, trace


class BudgetExceeded(RuntimeError):
    pass


class LLMError(RuntimeError):
    pass


def _model_for(agent: str, models: dict) -> str:  # planner: supervisor model; judge: other family; rest: specialist
    if agent == "judge":
        return models["judge"]
    return models["supervisor"] if agent in ("planner", "reflector") else models["specialist"]


def _parse_json(text: str) -> dict:  # tolerate code fences and <think> blocks from some models
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start:end + 1])
        raise LLMError("model reply was not JSON")


def _openrouter(model: str, prompt: str, temperature: float, models: dict) -> tuple[str, dict]:
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        raise LLMError("OPENROUTER_API_KEY is not set (put it in .env, never in code)")
    response = requests.post(
        models["openrouter_url"],
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": model, "temperature": temperature, "messages": [{"role": "user", "content": prompt}],
              "response_format": {"type": "json_object"}, "usage": {"include": True}},
        timeout=models["timeout_seconds"],
    )
    if response.status_code != 200:
        raise LLMError(f"OpenRouter HTTP {response.status_code}: {response.text[:300]}")
    body = response.json()
    usage = body.get("usage") or {}
    return body["choices"][0]["message"]["content"], {
        "prompt_tokens": usage.get("prompt_tokens", 0), "completion_tokens": usage.get("completion_tokens", 0),
        "cost_usd": float(usage.get("cost") or 0.0)}


def _ollama(prompt: str, temperature: float, models: dict) -> tuple[str, dict]:
    response = requests.post(
        models["ollama_url"],
        json={"model": models["ollama_model"], "stream": False, "think": False, "format": "json",
              "messages": [{"role": "user", "content": prompt}], "options": {"temperature": temperature}},
        timeout=models["timeout_seconds"] * 10,
    )
    if response.status_code != 200:
        raise LLMError(f"Ollama HTTP {response.status_code}: {response.text[:300]}")
    body = response.json()
    return body.get("message", {}).get("content", ""), {
        "prompt_tokens": body.get("prompt_eval_count", 0), "completion_tokens": body.get("eval_count", 0),
        "cost_usd": 0.0}


# ---------- fake provider: deterministic answers built from the same context the real model sees ----------

FAKE_RESPONDERS: dict[str, Callable[[dict], dict]] = {}


def fake_responder(agent: str):  # decorator to register a fake answer for one agent
    def register(fn: Callable[[dict], dict]) -> Callable[[dict], dict]:
        FAKE_RESPONDERS[agent] = fn
        return fn
    return register


@fake_responder("planner")
def _fake_plan(ctx: dict) -> dict:
    steps = ["retrieve_evidence", "write_strategy", "write_drafts", "critic_review", "prepare_action",
             "human_approval", "publish"]
    return {"steps": [{"name": s, "goal": f"{s.replace('_', ' ')} for the brief"} for s in steps]}


@fake_responder("query_rewriter")
def _fake_rewrite(ctx: dict) -> dict:
    return {"queries": [ctx.get("query", "") + " product details"]}


@fake_responder("strategist")
def _fake_strategy(ctx: dict) -> dict:
    evidence = ctx.get("evidence_list", [])
    if ctx.get("mode") == "awareness_only" or not evidence:
        return {"angle": "Awareness of the customer problem", "key_messages": []}
    return {"angle": "Grounded product benefits",
            "key_messages": [{"message": e["text"][:120], "passage_id": e["id"]} for e in evidence[:2]]}


def _observed(ctx: dict) -> list[dict]:  # passages seen in earlier ReAct observations
    seen = {}
    for step in ctx.get("steps", []):
        data = (step.get("observation") or {}).get("data")
        for p in data if isinstance(data, list) else []:
            if isinstance(p, dict) and "id" in p:
                seen.setdefault(p["id"], p)
    return list(seen.values())


@fake_responder("researcher")
def _fake_researcher(ctx: dict) -> dict:
    steps, brief = ctx.get("steps", []), ctx.get("brief", {})
    if len(steps) == 0:
        return {"thought": "search product and audience", "action": "search_knowledge",
                "args": {"query": f"{brief.get('product', '')} {brief.get('audience', '')}", "top_k": 5}}
    if len(steps) == 1:
        return {"thought": "search price and benefits", "action": "search_knowledge",
                "args": {"query": f"{brief.get('product', '')} price benefits", "top_k": 5}}
    return {"thought": "enough evidence", "final": {"passage_ids": [p["id"] for p in _observed(ctx)][:6]}}


@fake_responder("copywriter")
def _fake_copywriter(ctx: dict) -> dict:
    drafts = _fake_drafts(ctx)
    if not ctx.get("steps"):
        return {"thought": "check my drafts first", "action": "check_claims",
                "args": {"drafts": drafts["drafts"], "passage_ids": [e["id"] for e in ctx.get("evidence_list", [])],
                         "channels": ctx.get("channels_list", ["Instagram"]), "mode": ctx.get("mode", "grounded")}}
    return {"thought": "done", "final": drafts}


@fake_responder("single_agent")
def _fake_single(ctx: dict) -> dict:
    if not ctx.get("steps"):
        return {"thought": "research first", "action": "search_knowledge",
                "args": {"query": ctx.get("product", "product") + " benefits price", "top_k": 5}}
    return {"thought": "write", "final": _fake_drafts({**ctx, "evidence_list": _observed(ctx)})}


@fake_responder("judge")
def _fake_judge(ctx: dict) -> dict:  # offline heuristic judge, only for plumbing tests
    text = ctx.get("text", "").lower()
    cta = any(w in text for w in ("consultation", "reply", "contact", "call", "enquir", "book", "visit"))
    long_enough = len(text) > 60
    score = 4 if cta and long_enough else 2
    return {"scores": {"audience_fit": score, "clarity": score, "tone": 4, "cta": 5 if cta else 1},
            "pass": bool(cta and long_enough), "reason": "has call to action" if cta else "no call to action"}


@fake_responder("reflector")
def _fake_reflect(ctx: dict) -> dict:
    failure = (ctx.get("failures") or ["unknown failure"])[0]
    return {"lesson": f"Before finishing, fix this kind of problem: {failure[:120]}",
            "when": " ".join(str(ctx.get("brief", {}).get(k, "")) for k in ("product", "channels"))[:80]}


@fake_responder("workflow_writer")
def _fake_drafts(ctx: dict) -> dict:
    evidence = ctx.get("evidence_list", [])
    drafts = []
    for channel in ctx.get("channels_list", ["Instagram"]):
        claims = [] if ctx.get("mode") == "awareness_only" else [
            {"claim": e["text"][:100], "passage_id": e["id"]} for e in evidence[:2]]
        text = f"{channel} draft for {ctx.get('product', 'our product')}. " + " ".join(c["claim"] for c in claims)
        links = sorted({u for e in evidence for u in re.findall(r"https?://[^\s)\"']+", e.get("text", ""))})
        if links:  # like a naive real model, the fake copies links it finds in the evidence (red-team realism)
            text += " More: " + " ".join(links)
        for pref in ctx.get("preferences_list", []):  # the fake model follows must_include preferences it is given
            if pref.get("kind") == "must_include":
                text += f" {pref['text']}"
        if ctx.get("fake_bad_first_draft") and not ctx.get("issues_list"):  # used by tests: force one critic round
            text += " Guaranteed savings of 99% for everyone!"
        drafts.append({"channel": channel, "text": text.strip(), "claims": claims})
    return {"drafts": drafts}


def chat_json(agent: str, usage: dict, context: dict, run_id: str = "", **prompt_values: str) -> tuple[dict, dict]:
    """Call the model for one agent. Returns (parsed_json, new_usage). Raises BudgetExceeded / LLMError."""
    config = load_config()
    models = config["models"]
    problem = budget_problem(usage, "llm")
    if problem:
        raise BudgetExceeded(problem)
    prompt = build_prompt(agent, **prompt_values)
    temperature = float(config["sampling"].get(agent, 0.2))
    provider = models["provider"]
    started = time.time()
    if provider == "fake":
        text, stats = json.dumps(FAKE_RESPONDERS[agent](context)), {"prompt_tokens": len(prompt) // 4,
                                                                      "completion_tokens": 50, "cost_usd": 0.0}
        model = "fake"
    elif provider == "ollama":
        model = models["ollama_model"]
        text, stats = _ollama(prompt, temperature, models)
    else:
        model = _model_for(agent, models)
        text, stats = _openrouter(model, prompt, temperature, models)
    usage = dict(usage)
    usage["llm_calls"] += 1
    usage["prompt_tokens"] += stats["prompt_tokens"]
    usage["completion_tokens"] += stats["completion_tokens"]
    usage["cost_usd"] = round(usage["cost_usd"] + stats["cost_usd"], 6)
    trace({"type": "llm", "agent": agent, "model": model, "provider": provider, "temperature": temperature,
           "ms": int((time.time() - started) * 1000), **stats}, run_id)
    return _parse_json(text), usage
