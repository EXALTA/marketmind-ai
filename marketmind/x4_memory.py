"""Memory (X4.1). Policy: docs/memory_policy.md

Short-term : trim_texts() keeps prompts inside a token budget (newest/most relevant first, the rest cut
             with a marker); the ReAct scratchpad shortens old observations (x4_react.py).
Long-term  : SQLite store with namespaces, same shape as a LangGraph store (namespace tuple, key, value):
   ("prefs", company)     brand preferences a person entered, e.g. must_include / avoid wording
   ("episodes", company)  summary of each APPROVED and published campaign (expires after 365 days)
   ("lessons", "global")  Reflexion lessons; only status="approved" ones are ever retrieved (step 6)
Scoping    : agents read only their own company's namespaces; leads / personal data are never stored here.
Correction : put() overwrites a key; delete() removes one item; forget_company() removes everything for a
             company; every change is written to the audit table (what changed, not the content).
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

from .x_config import DATA_DIR, load_config

MEMORY_DB = DATA_DIR / "memory.db"
EPISODE_DAYS = 365
_WORD = re.compile(r"[a-z0-9]+")


# ---------------------------------------------------------------- short-term

def approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def trim_texts(texts: list[str], budget_tokens: int) -> list[str]:  # keep order; cut what does not fit
    out, used = [], 0
    for t in texts:
        cost = approx_tokens(t)
        if used + cost <= budget_tokens:
            out.append(t)
            used += cost
        elif budget_tokens - used > 40:
            keep = (budget_tokens - used) * 4
            out.append(t[:keep] + f" ...[trimmed {len(t) - keep} chars]")
            used = budget_tokens
        else:
            break
    return out


# ---------------------------------------------------------------- long-term store

def _settings() -> dict:
    return {"enabled": True, "short_term_tokens": 1800, "max_lessons": 5, **(load_config().get("memory") or {})}


def enabled() -> bool:  # env MARKETMIND_MEMORY=off|on overrides the config (memory-off experiment)
    import os
    env = os.getenv("MARKETMIND_MEMORY", "").lower()
    if env in ("off", "on"):
        return env == "on"
    return bool(_settings()["enabled"])


def _key_ns(namespace: tuple[str, ...]) -> str:
    return "/".join(n.strip().lower() for n in namespace)


class MemoryStore:
    def __init__(self, path: Path = MEMORY_DB):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._conn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS items (namespace TEXT, key TEXT, value TEXT, created REAL, "
                      "updated REAL, expires REAL, PRIMARY KEY (namespace, key))")
            c.execute("CREATE TABLE IF NOT EXISTS audit (ts REAL, action TEXT, namespace TEXT, key TEXT, actor TEXT)")

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def _audit(self, c, action: str, namespace: str, key: str, actor: str) -> None:
        c.execute("INSERT INTO audit VALUES (?, ?, ?, ?, ?)", (time.time(), action, namespace, key, actor))

    def put(self, namespace: tuple[str, ...], key: str, value: dict, ttl_days: float | None = None,
            actor: str = "system") -> None:
        ns, now = _key_ns(namespace), time.time()
        expires = now + ttl_days * 86400 if ttl_days else None
        with self._conn() as c:
            c.execute("INSERT INTO items VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(namespace, key) DO UPDATE SET "
                      "value = excluded.value, updated = excluded.updated, expires = excluded.expires",
                      (ns, key, json.dumps(value, ensure_ascii=False), now, now, expires))
            self._audit(c, "put", ns, key, actor)

    def get(self, namespace: tuple[str, ...], key: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT value FROM items WHERE namespace = ? AND key = ? AND (expires IS NULL OR expires > ?)",
                            (_key_ns(namespace), key, time.time())).fetchone()
        return json.loads(row[0]) if row else None

    def list(self, namespace: tuple[str, ...]) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT key, value, created FROM items WHERE namespace = ? AND (expires IS NULL OR "
                             "expires > ?) ORDER BY created", (_key_ns(namespace), time.time())).fetchall()
        return [{"key": k, "value": json.loads(v), "created": t} for k, v, t in rows]

    def search(self, namespace: tuple[str, ...], query: str, limit: int = 5) -> list[dict]:  # word overlap
        q = set(_WORD.findall(query.lower()))
        scored = []
        for item in self.list(namespace):
            words = set(_WORD.findall(json.dumps(item["value"]).lower()))
            overlap = len(q & words)
            if overlap:
                scored.append((overlap, item))
        return [i for _, i in sorted(scored, key=lambda x: -x[0])[:limit]]

    def delete(self, namespace: tuple[str, ...], key: str, actor: str = "user") -> bool:
        ns = _key_ns(namespace)
        with self._conn() as c:
            n = c.execute("DELETE FROM items WHERE namespace = ? AND key = ?", (ns, key)).rowcount
            self._audit(c, "delete", ns, key, actor)
        return bool(n)

    def forget_company(self, company: str, actor: str = "user") -> int:  # "forget my data"
        company = company.strip().lower()
        with self._conn() as c:
            n = c.execute("DELETE FROM items WHERE namespace IN (?, ?)",
                          (f"prefs/{company}", f"episodes/{company}")).rowcount
            self._audit(c, "forget_company", company, "*", actor)
        return n

    def purge_expired(self) -> int:
        with self._conn() as c:
            return c.execute("DELETE FROM items WHERE expires IS NOT NULL AND expires <= ?", (time.time(),)).rowcount

    def audit_log(self, limit: int = 50) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT ts, action, namespace, key, actor FROM audit ORDER BY ts DESC LIMIT ?",
                             (limit,)).fetchall()
        return [dict(zip(("ts", "action", "namespace", "key", "actor"), r)) for r in rows]


_STORE: MemoryStore | None = None


def store() -> MemoryStore:
    global _STORE
    if _STORE is None or _STORE.path != MEMORY_DB:
        _STORE = MemoryStore(MEMORY_DB)
    return _STORE


# ---------------------------------------------------------------- what the graph uses

def company_key(brief: dict) -> str:
    return (brief.get("company") or brief.get("product") or "default").strip().lower()


def add_preference(company: str, kind: str, text: str, actor: str = "user") -> str:
    """kind: must_include | avoid | style. Entered by a person, so it is stored without review."""
    if kind not in ("must_include", "avoid", "style"):
        raise ValueError("kind must be must_include, avoid or style")
    key = f"{kind}:{re.sub(r'[^a-z0-9]+', '-', text.lower())[:40]}"
    store().put(("prefs", company), key, {"kind": kind, "text": text}, actor=actor)
    return key


def preferences(company: str) -> list[dict]:
    return [i["value"] for i in store().list(("prefs", company))]


def remember_episode(brief: dict, payload: dict, published: dict) -> None:  # only after approval + publish
    company = company_key(brief)
    key = f"{int(time.time())}:{payload.get('run_id', '')}"
    summary = {"product": brief.get("product"), "channels": [d["channel"] for d in payload.get("drafts", [])],
               "first_lines": [d["text"][:120] for d in payload.get("drafts", [])],
               "post_ids": published.get("post_ids", [])}
    store().put(("episodes", company), key, summary, ttl_days=EPISODE_DAYS, actor="publisher")


def relevant_lessons(query: str) -> list[dict]:  # only approved lessons, only relevant ones
    limit = int(_settings()["max_lessons"])
    hits = store().search(("lessons", "global"), query, limit=limit * 3)
    return [h["value"] for h in hits if h["value"].get("status") == "approved"][:limit]


def memory_context(brief: dict) -> dict:
    """Text blocks for prompts. Empty when memory is switched off (memory-off experiment)."""
    if not enabled():
        return {"preferences": "(memory off)", "lessons": "(memory off)", "episodes": "(memory off)",
                "prefs_list": [], "lessons_list": []}
    company = company_key(brief)
    prefs = preferences(company)
    query = " ".join(str(brief.get(k, "")) for k in ("product", "audience", "objective", "channels"))
    lessons = relevant_lessons(query)
    episodes = [e["value"] for e in store().list(("episodes", company))][-3:]
    budget = int(_settings()["short_term_tokens"]) // 3
    return {
        "preferences": "\n".join(trim_texts([f"- {p['kind']}: {p['text']}" for p in prefs], budget)) or "(none)",
        "lessons": "\n".join(trim_texts([f"- When {l.get('when', 'always')}: {l['lesson']}" for l in lessons],
                                        budget)) or "(none)",
        "episodes": "\n".join(trim_texts([f"- {', '.join(e['channels'])}: {' | '.join(e['first_lines'])}"
                                          for e in episodes], budget)) or "(none)",
        "prefs_list": prefs, "lessons_list": lessons}
