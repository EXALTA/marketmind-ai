"""X7 web app: FastAPI + web form UI + streaming + approval screen + metrics.

    uvicorn marketmind.x7_app:app --host 0.0.0.0 --port 8000
    open http://localhost:8000

Security: set APP_PASSWORD (team login) and APP_SECRET (cookie signing) in .env. Without APP_PASSWORD the app
runs open for local development only and shows a warning banner. Nothing is ever published without a person
approving the exact payload hash on the approval screen.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import x4_memory as memory
from . import x5_approval as approval
from . import x5_outbox as outbox
from . import x7_metrics as metrics
from .x4_graph import build_graph, open_checkpointer
from .x4_state import Brief
from .x6_guardrails import check_input
from .x6_hooks import call_tool, new_usage
from .x7_runs import RunManager
from .x_config import DATA_DIR, load_config

WEB = Path(__file__).resolve().parent / "x7_web"
ALERTS_FILE = DATA_DIR / "alerts.jsonl"
COOKIE = "mm_session"

app = FastAPI(title="MarketMind AI", version=load_config()["version"])
app.mount("/static", StaticFiles(directory=WEB), name="static")
_checkpointer = open_checkpointer()
runs = RunManager({a: build_graph(_checkpointer, a) for a in ("team", "single", "workflow")})


# ---------------------------------------------------------------- auth (team password + signed cookie)

def _secret() -> bytes:
    return os.getenv("APP_SECRET", "dev-only-app-secret-change-me").encode()


def _sign(user: str, ts: int) -> str:
    return hmac.new(_secret(), f"{user}|{ts}".encode(), hashlib.sha256).hexdigest()


def current_user(request: Request) -> str:
    if not os.getenv("APP_PASSWORD"):
        return "local-dev"
    raw = request.cookies.get(COOKIE, "")
    try:
        user, ts, sig = raw.split("|")
        if hmac.compare_digest(sig, _sign(user, int(ts))) and time.time() - int(ts) < 12 * 3600:
            return user
    except ValueError:
        pass
    raise HTTPException(status_code=401, detail="login required")


class LoginIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    password: str


@app.post("/api/login")
def login(body: LoginIn, response: Response) -> dict:
    expected = os.getenv("APP_PASSWORD", "")
    if not expected or not hmac.compare_digest(body.password, expected):
        raise HTTPException(status_code=401, detail="wrong password")
    ts = int(time.time())
    response.set_cookie(COOKIE, f"{body.name}|{ts}|{_sign(body.name, ts)}", httponly=True, samesite="strict",
                        secure=os.getenv("COOKIE_SECURE", "0") == "1", max_age=12 * 3600)
    return {"ok": True, "user": body.name}


@app.post("/api/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE)
    return {"ok": True}


# ---------------------------------------------------------------- pages and health

@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/health")
def health() -> dict:
    cfg = load_config()
    return {"ok": True, "version": cfg["version"], "provider": cfg["models"]["provider"], "publish_mode": "mock",
            "auth": bool(os.getenv("APP_PASSWORD"))}


@app.get("/metrics")
def prometheus_metrics() -> Response:
    body, content_type = metrics.render()
    return Response(content=body, media_type=content_type)


@app.get("/api/me")
def me(user: str = Depends(current_user)) -> dict:
    return {"user": user, "auth": bool(os.getenv("APP_PASSWORD")),
            "grafana_url": os.getenv("GRAFANA_PUBLIC_URL", "http://localhost:3000")}


# ---------------------------------------------------------------- campaign runs

class RunIn(BaseModel):
    brief: Brief
    architecture: str = Field(default="team", pattern="^(team|single|workflow)$")


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(approve|edit|reject)$")
    payload_hash: str = ""
    edited_drafts: list[dict] | None = None
    reason: str = ""


@app.post("/api/runs")
def start_run(body: RunIn, user: str = Depends(current_user)) -> dict:
    return {"run_id": runs.start(body.brief.model_dump(), body.architecture, user)}


@app.get("/api/runs")
def list_runs(user: str = Depends(current_user)) -> list[dict]:
    return runs.list_runs()


@app.get("/api/runs/{run_id}")
def get_run(run_id: str, user: str = Depends(current_user)) -> dict:
    return runs.snapshot(run_id)


@app.get("/api/runs/{run_id}/stream")
async def stream(run_id: str, request: Request, since: int = 0, user: str = Depends(current_user)):
    async def gen():
        seq, idle = since, 0
        while not await request.is_disconnected() and idle < 1800:
            new = runs.events_since(run_id, seq)
            for event in new:
                yield f"id: {event['seq']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            seq += len(new)
            idle = 0 if new else idle + 1
            if idle and idle % 30 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.3)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache",
                                                                             "X-Accel-Buffering": "no"})


@app.post("/api/runs/{run_id}/decision")
def decide(run_id: str, body: DecisionIn, user: str = Depends(current_user)) -> dict:
    pending = runs.pending(run_id)
    if not pending:
        raise HTTPException(status_code=409, detail="nothing is waiting for approval in this run")
    if body.decision == "approve" and body.payload_hash != pending["payload_hash"]:
        raise HTTPException(status_code=409, detail="the payload changed after you looked at it; reload and review again")
    runs.decide(run_id, {**body.model_dump(), "reviewer": user})
    return {"ok": True}


# ---------------------------------------------------------------- posts, memory, leads, alerts

@app.get("/api/posts")
def posts(user: str = Depends(current_user)) -> list[dict]:
    return outbox.list_posts(limit=50)


class PrefIn(BaseModel):
    kind: str = Field(pattern="^(must_include|avoid|style)$")
    text: str = Field(min_length=2, max_length=200)


@app.get("/api/memory/{company}")
def memory_list(company: str, user: str = Depends(current_user)) -> dict:
    return {"preferences": memory.store().list(("prefs", company.lower())),
            "episodes": memory.store().list(("episodes", company.lower()))}


@app.post("/api/memory/{company}")
def memory_add(company: str, body: PrefIn, user: str = Depends(current_user)) -> dict:
    if not check_input(body.text)["allowed"]:
        raise HTTPException(status_code=400, detail="this preference was blocked by the guardrails")
    return {"key": memory.add_preference(company.lower(), body.kind, body.text, actor=user)}


@app.delete("/api/memory/{company}")
def memory_forget(company: str, user: str = Depends(current_user)) -> dict:
    return {"deleted": memory.store().forget_company(company, actor=user)}


class LeadIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    company: str = ""
    contact: str = Field(min_length=5, max_length=80)
    location: str = ""
    requirement: str = ""
    timeline: str = ""


class LeadApproveIn(BaseModel):
    lead: LeadIn
    payload_hash: str


@app.post("/api/leads/prepare")
def lead_prepare(body: LeadIn, user: str = Depends(current_user)) -> dict:
    lead = body.model_dump()
    score, _ = call_tool("lead_agent", "score_lead", new_usage(), "lead", **lead)
    payload = {"action": "save_lead", "lead": lead}
    return {"score": score.get("data"), "payload": payload, "payload_hash": approval.payload_hash(payload)}


@app.post("/api/leads/approve")
def lead_approve(body: LeadApproveIn, user: str = Depends(current_user)) -> dict:
    payload = {"action": "save_lead", "lead": body.lead.model_dump()}
    if approval.payload_hash(payload) != body.payload_hash:
        raise HTTPException(status_code=409, detail="lead changed after review; prepare it again")
    token = approval.issue_token(payload, user)
    result, _ = call_tool("lead_agent", "save_lead", new_usage(), "lead", lead=payload["lead"], approval_token=token)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result["data"]


@app.get("/api/leads")
def leads(user: str = Depends(current_user)) -> list[dict]:
    return outbox.list_leads(20)


@app.post("/api/alerts")
async def alert_webhook(request: Request) -> dict:  # Alertmanager posts here (docker network only)
    token = os.getenv("ALERT_WEBHOOK_TOKEN")
    if token and request.headers.get("authorization") != f"Bearer {token}":
        raise HTTPException(status_code=401)
    body = await request.json()
    ALERTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with ALERTS_FILE.open("a", encoding="utf-8") as handle:
        for a in body.get("alerts", []):
            handle.write(json.dumps({"received": time.time(), "status": a.get("status"),
                                     "name": a.get("labels", {}).get("alertname"),
                                     "summary": a.get("annotations", {}).get("summary")}) + "\n")
    return {"ok": True}


@app.get("/api/alerts")
def alerts(user: str = Depends(current_user)) -> list[dict]:
    if not ALERTS_FILE.exists():
        return []
    rows = [json.loads(l) for l in ALERTS_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    return rows[-10:][::-1]
