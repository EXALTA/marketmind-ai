"""MarketMind AI - specialist agents.

Strategy, content, lead and compliance agents. The compliance agent runs the
output guardrail and always requires human review.

Used by: x4.py through run_specialists().
"""

from __future__ import annotations  # allow modern type hints

from dataclasses import dataclass, field  # dataclass makes simple data classes quickly
from typing import Any  # Any means any type

from guardrails import check_output  # output guardrail that finds forbidden claims


@dataclass  # turn the class below into a dataclass
class AgentMessage:  # message that one agent sends to the next
    sender: str  # name of the agent that sent it
    purpose: str  # what the message is for
    payload: dict[str, Any]  # the actual data of the message
    warnings: list[str] = field(default_factory=list)  # warnings list, empty by default


def strategy_agent(context: dict) -> AgentMessage:  # strategy agent: decides the campaign angle
    profile = context.get("company_context", {})  # company details from the context
    return AgentMessage("strategy_agent", "campaign angle", {  # create the strategy message
        "angle": f"Connect {profile.get('products', 'the product')} to the verified customer problem.",  # angle: link the product to the verified customer problem
        "audience": context.get("inputs", {}).get("audience", "not provided"),  # target audience from the inputs
        "must_verify": ["price", "performance claims", "certifications", "customer numbers"],  # things that must be verified before use
    })


def content_agent(context: dict, strategy: AgentMessage) -> AgentMessage:  # content agent: plans drafts for each channel
    return AgentMessage("content_agent", "channel drafts", {  # create the content message
        "channels": context.get("inputs", {}).get("channels", []),  # channels to write for, e.g. Instagram
        "rule": "one message, one evidence-backed benefit, one CTA",  # writing rule for every draft
        "strategy_used": strategy.payload,  # include the strategy that was used
    })


def lead_agent(context: dict) -> AgentMessage:  # lead agent: defines what lead details to collect
    return AgentMessage("lead_agent", "lead qualification", {  # create the lead message
        "fields": ["name", "company", "contact", "location", "requirement", "timeline"],  # lead fields to collect
        "human_handoff_required": True,  # a human must take over the lead
    })


def compliance_agent(context: dict, draft: AgentMessage) -> AgentMessage:  # compliance agent: checks drafts for unsafe claims
    text = str(draft.payload)  # turn the draft data into text
    result = check_output(text)  # run the output guardrail on it
    return AgentMessage("compliance_agent", "claims and safety review", {  # create the compliance message
        "allowed": result["allowed"],  # True if no forbidden claim was found
        "hits": result["claim_or_safety_hits"],  # list of forbidden phrases found
        "human_review_required": True,  # a human must still review it
    })


def run_specialists(context: dict) -> dict:  # run all four agents in order and collect their results
    strategy = strategy_agent(context)  # step 1: strategy
    content = content_agent(context, strategy)  # step 2: content, using the strategy
    lead = lead_agent(context)  # step 3: lead fields
    compliance = compliance_agent(context, content)  # step 4: compliance check of the content
    return {  # return every agent's result
        "strategy": strategy.__dict__,  # strategy result as a dictionary
        "content": content.__dict__,  # content result as a dictionary
        "lead": lead.__dict__,  # lead result as a dictionary
        "compliance": compliance.__dict__,  # compliance result as a dictionary
    }
