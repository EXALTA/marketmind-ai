"""Mock publishing portal (its own SQLite database). Nothing is sent to real social networks.

Step 3 moves this behind the MCP action server; the approval check stays the same.
"""

from __future__ import annotations

import json
import sqlite3
import time

from .x_config import DATA_DIR

PORTAL_DB = DATA_DIR / "mock_portal.db"


def _connect() -> sqlite3.Connection:
    PORTAL_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(PORTAL_DB)
    conn.execute("CREATE TABLE IF NOT EXISTS posts (id INTEGER PRIMARY KEY, run_id TEXT, channel TEXT, text TEXT, "
                 "payload_hash TEXT, reviewer TEXT, created REAL, product TEXT DEFAULT '')")
    conn.execute("CREATE TABLE IF NOT EXISTS leads (id INTEGER PRIMARY KEY, name TEXT, company TEXT, contact TEXT, "
                 "location TEXT, requirement TEXT, timeline TEXT, payload_hash TEXT, reviewer TEXT, created REAL)")
    return conn


def publish(run_id: str, payload: dict, token: dict) -> dict:  # called only after verify_token() passed
    with _connect() as conn:
        ids = []
        for draft in payload["drafts"]:
            cur = conn.execute("INSERT INTO posts (run_id, channel, text, payload_hash, reviewer, created, product) "
                               "VALUES (?, ?, ?, ?, ?, ?, ?)", (run_id, draft["channel"], draft["text"],
                                                                token["payload_hash"], token["reviewer"], time.time(),
                                                                payload.get("product", "")))
            ids.append(cur.lastrowid)
    return {"post_ids": ids, "mock": True}


def list_posts(run_id: str | None = None, product: str | None = None, limit: int = 50) -> list[dict]:
    where, args = [], []
    if run_id:
        where.append("run_id = ?"); args.append(run_id)
    if product:
        where.append("lower(product) = lower(?)"); args.append(product)
    sql = "SELECT id, run_id, channel, text, payload_hash, reviewer, created, product FROM posts"
    sql += (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY created DESC LIMIT ?"
    with _connect() as conn:
        rows = conn.execute(sql, (*args, limit)).fetchall()
    keys = ["id", "run_id", "channel", "text", "payload_hash", "reviewer", "created", "product"]
    return [dict(zip(keys, row)) for row in rows]


def save_lead(lead: dict, token: dict) -> dict:  # called only after verify_token() passed
    with _connect() as conn:
        cur = conn.execute("INSERT INTO leads (name, company, contact, location, requirement, timeline, payload_hash, "
                           "reviewer, created) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (lead.get("name", ""), lead.get("company", ""), lead.get("contact", ""),
                            lead.get("location", ""), lead.get("requirement", ""), lead.get("timeline", ""),
                            token["payload_hash"], token["reviewer"], time.time()))
    return {"lead_id": cur.lastrowid}


def list_leads(limit: int = 20) -> list[dict]:  # contact details are masked for agents
    with _connect() as conn:
        rows = conn.execute("SELECT id, name, company, contact, location, requirement, timeline, created FROM leads "
                            "ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        contact = str(r[3])
        out.append({"id": r[0], "name": r[1][:1] + "***" if r[1] else "", "company": r[2],
                    "contact": ("*" * max(len(contact) - 2, 0)) + contact[-2:], "location": r[4],
                    "requirement": r[5], "timeline": r[6], "created": r[7]})
    return out


def dumps(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)
