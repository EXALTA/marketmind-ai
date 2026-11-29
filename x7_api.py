"""MarketMind AI - X7: FastAPI service.

Endpoints: GET /health, POST /campaign/plan, POST /lead/prepare, GET /leads,
POST /approval. Every request passes the input guardrail; nothing is
published automatically.

Steps:
    1. pip install -r requirements.txt
    2. uvicorn x7_api:app --reload
    3. Open http://127.0.0.1:8000/docs
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
from pathlib import Path  # Path handles file and folder paths
from typing import Any  # Any means any type

from fastapi import FastAPI, HTTPException  # FastAPI builds the web API; HTTPException returns an error response

from guardrails import check_input  # input guardrail that blocks unsafe requests
from mcp_servers.action_server import prepare_action  # prepares an action that waits for approval
from mcp_servers.records_server import add_lead, list_leads  # save and list leads
from schemas import ApprovalPayload, CampaignRequest  # data models for approval and campaign requests


ROOT = Path(__file__).resolve().parent  # project folder (where this file is)
OUT = ROOT / "data_output"  # output folder
PLAN_FILE = OUT / "campaign_plan.json"  # campaign plan file path

app = FastAPI(title="MarketMind AI", version="0.1.0")  # create the FastAPI app


@app.get("/health")  # GET /health route
def health() -> dict:  # health check: shows the service is running
    return {"ok": True, "service": "marketmind-ai", "publish_allowed": False}  # service is up; publishing is always off


@app.post("/campaign/plan")  # POST /campaign/plan route
def campaign_plan(request: CampaignRequest) -> dict:  # create a campaign plan from a request
    guard = check_input(request.model_dump_json())  # check the whole request with the input guardrail
    if not guard["allowed"]:  # if the request is unsafe
        raise HTTPException(status_code=400, detail="Input guardrail blocked the request.")  # reject it with HTTP 400
    plan = {  # build the plan
        "schema_version": "x7-plan-0.1",  # version of the plan format
        "request": request.model_dump(),  # the request data
        "status": "plan_created",  # status of the plan
        "human_approval_required": True,  # a human must approve it
        "publish_allowed": False,  # publishing is not allowed
    }
    PLAN_FILE.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")  # save the plan to campaign_plan.json
    return plan  # return the plan to the caller


@app.post("/lead/prepare")  # POST /lead/prepare route
def prepare_lead(lead: dict[str, Any]) -> dict:  # prepare a lead to be saved later
    return prepare_action("write_lead", lead)  # create a 'write_lead' action that waits for approval


@app.get("/leads")  # GET /leads route
def get_leads() -> dict:  # return the saved leads
    return list_leads()  # read leads from leads.jsonl


@app.post("/approval")  # POST /approval route
def approval(payload: ApprovalPayload) -> dict:  # receive a human decision for an action
    if payload.decision != "approve":  # if the decision is edit or reject
        return {"ok": True, "status": payload.decision, "external_side_effect": False}  # return the decision; nothing is done
    return {"ok": True, "status": "approved_for_later_mock_action", "external_side_effect": False, "action_id": payload.action_id}  # approved: marked for a later mock action, nothing sent outside
