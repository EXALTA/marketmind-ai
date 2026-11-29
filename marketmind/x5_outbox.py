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
                 "payload_hash TEXT, reviewer TEXT, created REAL)")
    return conn


def publish(run_id: str, payload: dict, token: dict) -> dict:  # called only after verify_token() passed
    with _connect() as conn:
        ids = []
        for draft in payload["drafts"]:
            cur = conn.execute("INSERT INTO posts (run_id, channel, text, payload_hash, reviewer, created) "
                               "VALUES (?, ?, ?, ?, ?, ?)", (run_id, draft["channel"], draft["text"],
                                                             token["payload_hash"], token["reviewer"], time.time()))
            ids.append(cur.lastrowid)
    return {"post_ids": ids, "mock": True}


def list_posts(run_id: str | None = None) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("SELECT id, run_id, channel, text, payload_hash, reviewer, created FROM posts" +
                            (" WHERE run_id = ?" if run_id else ""), (run_id,) if run_id else ()).fetchall()
    keys = ["id", "run_id", "channel", "text", "payload_hash", "reviewer", "created"]
    return [dict(zip(keys, row)) for row in rows]


def dumps(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)
