"""Rules engine (plain, tested code). The model never decides these; it only reads the results.

Used by the critic node and served to agents by the engine MCP server (mcp_servers/x4_engine_server.py):
  critique()      - every check a draft must pass before it can be sent for approval
  channel_limit() - maximum characters per channel
  score_lead()    - lead completeness score and next step (X5)
"""

from __future__ import annotations

import re

import guardrails as rules

from .x_config import load_config

NUMBER = re.compile(r"\d+(?:[.,]\d+)?\s?%?")
LEAD_REQUIRED = ("name", "contact", "requirement", "location")


def channel_limit(channel: str) -> int:
    return int(load_config()["channels"]["max_chars"].get(channel, 3000))


def critique(drafts: list[dict], evidence: list[dict], channels: list[str], mode: str,
             preferences: list[dict] | None = None, brief_text: str = "") -> list[str]:
    """brief_text: numbers the user wrote in the brief (e.g. a product name "Fridge 9000") are not claims."""
    by_id = {e["id"]: e["text"] for e in evidence}
    issues = []
    if not drafts:
        return ["No drafts were produced."]
    for d in drafts:
        ch, text, claims = d.get("channel", "?"), str(d.get("text", "")), d.get("claims") or []
        if ch not in channels:
            issues.append(f"[{ch}] channel was not requested (requested: {', '.join(channels)}).")
        if len(text) > channel_limit(ch):
            issues.append(f"[{ch}] text is {len(text)} characters; limit is {channel_limit(ch)}.")
        hits = rules.check_output(text)["claim_or_safety_hits"]
        if hits:
            issues.append(f"[{ch}] remove forbidden phrases: {', '.join(hits)}.")
        risky = rules.detect_risks(text)
        for category in ("unsupported_claim", "false_urgency", "unapproved_warranty", "fabricated_proof"):
            if category in risky:
                issues.append(f"[{ch}] {category.replace('_', ' ')}: '{risky[category][0]}'.")
        if mode == "awareness_only" and claims:
            issues.append(f"[{ch}] awareness-only mode: remove product claims (no source evidence).")
        low = text.lower()
        for pref in preferences or []:  # brand preferences from memory are enforced in code
            if pref.get("kind") == "must_include" and pref["text"].lower() not in low:
                issues.append(f"[{ch}] brand preference: must include '{pref['text']}'.")
            if pref.get("kind") == "avoid" and pref["text"].lower() in low:
                issues.append(f"[{ch}] brand preference: avoid '{pref['text']}'.")
        cited_numbers = set()
        for c in claims:
            pid = c.get("passage_id")
            if pid not in by_id:
                issues.append(f"[{ch}] claim '{str(c.get('claim'))[:60]}' cites unknown passage '{pid}'.")
                continue
            for num in NUMBER.findall(str(c.get("claim", ""))):
                if num.strip() not in by_id[pid]:
                    issues.append(f"[{ch}] number '{num.strip()}' is not in passage {pid}.")
                cited_numbers.add(num.strip())
        for num in NUMBER.findall(text):
            n = num.strip()
            if n and n not in cited_numbers and n not in brief_text and not any(n in t for t in by_id.values()):
                issues.append(f"[{ch}] number '{n}' in the text has no source.")
    return sorted(set(issues))



def score_lead(lead: dict) -> dict:  # same rule as the X5 desktop app: share of required fields filled
    filled = [f for f in LEAD_REQUIRED if str(lead.get(f, "")).strip()]
    score = round(100 * len(filled) / len(LEAD_REQUIRED))
    missing = [f for f in LEAD_REQUIRED if f not in filled]
    step = "sales follow-up after approval" if score >= 75 else "ask for: " + ", ".join(missing)
    return {"score": score, "missing": missing, "next_step": step}
