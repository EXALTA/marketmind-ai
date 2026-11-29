"""Typed graph state and typed hand-off messages."""

from __future__ import annotations

import operator
from typing import Annotated, Literal, Optional, TypedDict

from pydantic import BaseModel, Field


class Brief(BaseModel):  # what the user submits through the web form
    company: str = ""
    product: str
    audience: str
    channels: list[str] = Field(default_factory=lambda: ["Instagram"])
    objective: str = "Generate qualified leads"
    tone: str = "Professional, clear, trustworthy"
    offer: str = ""


class PlanStep(BaseModel):
    name: str
    goal: str = ""
    status: Literal["todo", "done", "failed", "skipped"] = "todo"
    note: str = ""


class Plan(BaseModel):  # the plan object shown to the user; version increases on every replan
    version: int = 1
    steps: list[PlanStep]
    replans: list[str] = Field(default_factory=list)


class Handoff(BaseModel):  # typed message from one agent to the next
    sender: str
    receiver: str
    purpose: str
    payload: dict


class CampaignState(TypedDict, total=False):
    run_id: str
    architecture: Literal["team", "single", "workflow"]
    lessons_text: str                 # approved lessons relevant to this brief (long-term memory)
    preferences_text: str             # brand preferences (long-term memory)
    episodes_text: str                # recent approved campaigns (long-term memory)
    preferences: list[dict]           # same preferences as data, enforced by the critic
    brief: dict                       # Brief as dict (dicts checkpoint cleanly)
    blocked: bool                     # set by the input guardrail
    block_reason: str
    plan: dict                        # Plan as dict
    mode: Literal["grounded", "awareness_only"]
    evidence: list[dict]              # retrieved passages: id, text, source, date, score
    strategy: dict
    drafts: list[dict]
    issues: list[str]                 # critic issues for the copywriter
    critic_rounds: int
    action: Optional[dict]            # exact payload waiting for approval
    action_hash: str
    approval: Optional[dict]          # approval token (only after a human approves)
    decision: str                     # approve | edit | reject
    published: Optional[dict]
    reply: str
    usage: dict                       # budget counters
    handoffs: Annotated[list[dict], operator.add]   # appended by each agent
    events: Annotated[list[dict], operator.add]     # plan/replan/critic/approval events for the UI and traces
