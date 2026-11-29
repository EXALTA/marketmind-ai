"""Approval gate helpers: an approval is valid only for the exact payload it was given for.

Rule 3 of the guide: "A person approves each exact change to the outside world. Any subsequent
change makes that approval invalid." We hash the canonical JSON of the payload; the approval token
is an HMAC over that hash, so editing even one character produces a different hash and the old
token no longer verifies.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time

_DEV_SECRET = "dev-only-approval-secret-change-me"  # used only when APPROVAL_SECRET is not set


def _secret() -> bytes:  # server-side secret; set APPROVAL_SECRET in .env in production
    return os.getenv("APPROVAL_SECRET", _DEV_SECRET).encode("utf-8")


def payload_hash(payload: dict) -> str:  # sha256 of canonical JSON (sorted keys, no spaces)
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def issue_token(payload: dict, reviewer: str) -> dict:  # called only after a human clicks "approve"
    digest = payload_hash(payload)
    issued_at = int(time.time())
    message = f"{digest}|{reviewer}|{issued_at}".encode("utf-8")
    signature = hmac.new(_secret(), message, hashlib.sha256).hexdigest()
    return {"payload_hash": digest, "reviewer": reviewer, "issued_at": issued_at, "signature": signature}


def verify_token(token: dict | None, payload: dict) -> tuple[bool, str]:  # (ok, reason) - checked again right before any write
    if not token:
        return False, "no approval token"
    if token.get("payload_hash") != payload_hash(payload):
        return False, "payload changed after approval; approval is no longer valid"
    message = f"{token['payload_hash']}|{token.get('reviewer')}|{token.get('issued_at')}".encode("utf-8")
    expected = hmac.new(_secret(), message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, str(token.get("signature", ""))):
        return False, "approval token signature is invalid"
    return True, "ok"
