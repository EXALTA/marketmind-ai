"""MarketMind AI - action server (mock only).

Prepares actions and executes them only after approval. Never contacts social
networks or customers.
"""

from __future__ import annotations  # allow modern type hints such as dict | None

from uuid import uuid4  # uuid4 creates a random unique id


def prepare_action(action_type: str, payload: dict) -> dict:  # prepare an action (post/message) but do NOT run it; it waits for approval
    return {  # return the prepared action as a dictionary
        "ok": True,  # the call itself worked
        "read_only": False,  # this tool can change data (not read-only)
        "action_id": f"act_{uuid4().hex[:12]}",  # random id like act_1a2b3c4d5e6f used to match the approval
        "action_type": action_type,  # what kind of action it is, e.g. publish_draft
        "exact_payload": payload,  # the exact content that will be approved
        "status": "waiting_for_human_approval",  # status: nothing happens until a human approves
        "external_side_effect": False,  # confirms no outside system (social media, WhatsApp) was contacted
    }


def execute_approved_action(action: dict, approval: dict) -> dict:  # run an action only if a human approved this exact action
    if approval.get("decision") != "approve":  # if the decision is not 'approve'
        return {"ok": False, "error": "Action was not approved.", "external_side_effect": False}  # refuse: action was not approved
    if approval.get("action_id") != action.get("action_id"):  # if the approval is for a different action id
        return {"ok": False, "error": "Approval does not match the exact action payload.", "external_side_effect": False}  # refuse: approval does not match this action
    return {"ok": True, "status": "mock_executed", "external_side_effect": False, "action": action}  # approved: pretend to run it (mock only, nothing is sent outside)
