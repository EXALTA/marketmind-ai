"""MarketMind AI - orchestrator.

Plan -> execute -> review loop. The request first passes the input guardrail;
the run always stops at the human approval gate.
"""

from __future__ import annotations  # allow modern type hints

from dataclasses import dataclass, field  # dataclass makes simple data classes quickly
from typing import Any, Callable  # type helpers: Any and Callable (function type)

from agents import run_specialists  # runs the four specialist agents
from guardrails import check_input  # input guardrail that blocks unsafe requests


@dataclass  # turn the class below into a dataclass
class CampaignState:  # holds everything about one campaign run
    request: dict[str, Any]  # the user's campaign request
    evidence: list[dict[str, Any]] = field(default_factory=list)  # source evidence for the campaign
    plan: dict[str, Any] = field(default_factory=dict)  # the campaign plan
    specialist_results: dict[str, Any] = field(default_factory=dict)  # results from the specialist agents
    events: list[dict[str, Any]] = field(default_factory=list)  # log of every step in the run
    retries: int = 0  # number of retries
    approval_required: bool = True  # a human approval is always required


def run_campaign(state: CampaignState, llm_step: Callable[[CampaignState], dict] | None = None) -> CampaignState:  # run one campaign: guardrail -> plan -> agents -> optional LLM -> approval gate
    text = str(state.request)  # turn the request into text
    guard = check_input(text)  # check the request with the input guardrail
    state.events.append({"node": "input_guardrail", "result": guard})  # log the guardrail result
    if not guard["allowed"]:  # if the request is unsafe
        state.events.append({"node": "stopped", "reason": "prompt injection detected"})  # log that the run was stopped
        return state  # stop here and return

    state.plan = {  # create the campaign plan from the request
        "objective": state.request.get("objective", ""),  # campaign objective
        "audience": state.request.get("audience", ""),  # target audience
        "channels": state.request.get("channels", []),  # channels to use
        "status": "planned",  # mark the plan as planned
    }
    state.events.append({"node": "supervisor", "action": "plan created"})  # log that the plan was created
    context = {"inputs": state.request, "source_references": state.evidence}  # context passed to the agents
    state.specialist_results = run_specialists(context)  # run the specialist agents
    state.events.append({"node": "specialists", "agents": list(state.specialist_results)})  # log which agents ran

    if llm_step is not None:  # if an LLM step function was given
        state.plan["draft"] = llm_step(state)  # generate the draft with the LLM
        state.events.append({"node": "llm_generation", "status": "completed"})  # log that generation finished
    state.events.append({"node": "approval_gate", "status": "waiting_for_human"})  # last step: wait for a human to approve
    return state  # return the full run state
