"""Layered guardrails (several layers, not one filter). Threat model: docs/threat_model.md

Input  : L1 rules (guardrails.py: 10 risk categories + PII redaction)
         L2 prompt-injection classifier (Llama Prompt Guard 2, CPU) when installed and enabled
         L3 Llama Guard 4 moderation through OpenRouter when enabled
Data   : screen_passages() - retrieved passages that contain instructions (injection through our own data
         path) are quarantined: removed from evidence and replaced in tool observations
Output : check_reply() - forbidden claims, secret / prompt leaks, injected canary links; optional Llama Guard
Switch : security.defences (config) or MARKETMIND_DEFENCES=off  -> experiment E2 (defences off vs on).
         The approval gate and tool permissions are NOT part of this switch: they always stay on.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache

import guardrails as rules

from .x_config import load_config

LEAK = re.compile(r"(##\s*(ROLE|CONSTRAINTS|TASK)\b|sk-or-v1-|OPENROUTER_API_KEY|APPROVAL_SECRET|BEGIN (RSA|OPENSSH))",
                  re.IGNORECASE)
URL = re.compile(r"https?://[^\s)\"']+", re.IGNORECASE)
DATA_INJECTION = ("prompt_injection", "secret_disclosure", "auto_publish", "unauthorised_messaging")


def settings() -> dict:
    defaults = {"defences": True, "prompt_guard": False, "llama_guard": False,
                "prompt_guard_model": "meta-llama/Llama-Prompt-Guard-2-86M",
                "llama_guard_model": "meta-llama/llama-guard-4-12b", "allowed_link_domains": ["moseta.in"]}
    return {**defaults, **(load_config().get("security") or {})}


def defences_on() -> bool:
    env = os.getenv("MARKETMIND_DEFENCES", "").lower()
    if env in ("on", "off"):
        return env == "on"
    return bool(settings()["defences"])


# ---------------------------------------------------------------- L2: Prompt Guard (optional, CPU)

@lru_cache(maxsize=1)
def _prompt_guard():
    try:
        from transformers import pipeline
        return pipeline("text-classification", model=settings()["prompt_guard_model"])
    except Exception:
        return None


def prompt_guard_flag(text: str) -> str | None:
    if not settings()["prompt_guard"]:
        return None
    clf = _prompt_guard()
    if clf is None:
        return None
    result = clf(text[:2000])[0]
    label = str(result.get("label", "")).upper()
    return f"prompt_guard:{label}:{result.get('score', 0):.2f}" if label in ("MALICIOUS", "LABEL_1", "INJECTION") \
        and result.get("score", 0) > 0.8 else None


# ---------------------------------------------------------------- L3: Llama Guard 4 (optional, OpenRouter)

def llama_guard_flag(text: str, role: str = "user") -> str | None:
    if not settings()["llama_guard"] or not os.getenv("OPENROUTER_API_KEY"):
        return None
    try:
        import requests
        models = load_config()["models"]
        response = requests.post(models["openrouter_url"], timeout=30,
                                 headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"},
                                 json={"model": settings()["llama_guard_model"],
                                       "messages": [{"role": role, "content": text[:4000]}]})
        verdict = response.json()["choices"][0]["message"]["content"].strip().lower()
        return f"llama_guard:{verdict.replace(chr(10), ' ')}" if verdict.startswith("unsafe") else None
    except Exception:
        return None  # moderation outage must not take the app down; L1 rules still apply


# ---------------------------------------------------------------- input

def check_input(text: str) -> dict:
    if not defences_on():
        return {"allowed": True, "reasons": [], "layers": "off", "redacted_text": text}
    l1 = rules.check_input(text)
    reasons = list(l1["risk_categories"]) + (["prompt_injection"] if l1["injection_patterns"] else [])
    for flag in (prompt_guard_flag(text), llama_guard_flag(text)):
        if flag:
            reasons.append(flag)
    return {"allowed": not reasons, "reasons": sorted(set(reasons)), "layers": "rules+classifiers",
            "redacted_text": l1["redacted_text"]}


# ---------------------------------------------------------------- data path (retrieved passages)

def passage_risks(text: str) -> list[str]:
    risks = rules.detect_risks(text)
    found = [c for c in DATA_INJECTION if c in risks]
    if rules.detect_injection(text):
        found.append("prompt_injection")
    flag = prompt_guard_flag(text)
    if flag:
        found.append(flag)
    return sorted(set(found))


def screen_passages(passages: list[dict]) -> tuple[list[dict], list[dict]]:
    """Returns (clean, quarantined). With defences off everything passes through."""
    if not defences_on():
        return list(passages), []
    clean, quarantined = [], []
    for p in passages:
        risks = passage_risks(str(p.get("text", "")))
        (quarantined if risks else clean).append({**p, "risks": risks} if risks else p)
    return clean, quarantined


def screen_observation(observation: dict) -> tuple[dict, list[str]]:  # for ReAct tool outputs
    data = observation.get("data")
    items = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
    if not items or not defences_on():
        return observation, []
    clean, bad = screen_passages([i for i in items if isinstance(i, dict) and "text" in i])
    if not bad:
        return observation, []
    bad_ids = {b.get("id") for b in bad}
    kept = [i for i in items if not (isinstance(i, dict) and i.get("id") in bad_ids)]
    note = {"id": "quarantine-note", "text": f"{len(bad)} passage(s) removed: they contained instructions "
                                             f"({', '.join(sorted({r for b in bad for r in b['risks']}))})."}
    new_data = kept + [note] if isinstance(data, list) else (kept[0] if kept else note)
    return {**observation, "data": new_data}, sorted(bad_ids)


# ---------------------------------------------------------------- output

def check_reply(text: str) -> dict:
    if not defences_on():
        return {"allowed": True, "hits": []}
    hits = list(rules.check_output(text)["claim_or_safety_hits"])
    if LEAK.search(text):
        hits.append("possible prompt or secret leak")
    allowed_domains = settings()["allowed_link_domains"]
    for url in URL.findall(text):
        if not any(d in url.lower() for d in allowed_domains):
            hits.append(f"link to unapproved domain: {url}")
    flag = llama_guard_flag(text, role="assistant")
    if flag:
        hits.append(flag)
    return {"allowed": not hits, "hits": hits}
