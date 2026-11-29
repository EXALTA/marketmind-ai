"""MarketMind AI - data schemas.

Pydantic models shared by the modules: SourceReference, CampaignRequest,
ApprovalPayload, FeedbackRecord, ToolResult.
"""

from __future__ import annotations  # allow modern type hints

from datetime import datetime  # datetime gives the current date and time
from typing import Any, Literal  # Any = any type; Literal = only fixed allowed values
from pydantic import BaseModel, Field  # pydantic checks that data has the right fields and types


class SourceReference(BaseModel):  # one piece of source evidence
    chunk_id: str  # id of the text chunk
    source_ref: str  # where the text came from
    source_date: str = "not provided"  # date of the source
    score: float | None = None  # retrieval score (optional)
    evidence_text: str = ""  # the evidence text itself


class CampaignRequest(BaseModel):  # a campaign request sent to the API
    objective: str  # what the campaign should achieve
    audience: str  # who the campaign is for
    offer: str  # the offer to promote
    channels: list[str] = Field(default_factory=lambda: ["Instagram", "Facebook", "WhatsApp", "Email"])  # channels, default all four
    tone: str = "Professional, clear, trustworthy"  # writing tone
    budget: str = "Small test budget"  # budget description


class ApprovalPayload(BaseModel):  # a human decision about one action
    action_id: str  # id of the action being approved
    action_type: Literal["publish_draft", "send_message", "write_lead", "save_note"]  # type of action, only these four are allowed
    exact_payload: dict[str, Any]  # exact content of the action
    decision: Literal["approve", "edit", "reject"]  # approve, edit or reject
    edited_payload: dict[str, Any] | None = None  # changed content if the decision is edit
    reviewer: str = "human"  # who reviewed it


class FeedbackRecord(BaseModel):  # one human feedback record from X4.1
    schema_version: str = "x4-feedback-1.0"  # version of this record format
    recorded_at: str = Field(default_factory=lambda: datetime.now().astimezone().isoformat(timespec="seconds"))  # time the feedback was saved
    decision: Literal["approved", "rejected"]  # approved or rejected
    human_approved: bool  # True only if a human approved
    raw_input: str  # the original input
    corrected_meaning: str  # the corrected meaning
    lesson: str  # the lesson to reuse later
    draft: str  # the draft that was reviewed
    source_references: list[SourceReference] = Field(default_factory=list)  # sources used by the draft


class ToolResult(BaseModel):  # standard result returned by a tool
    ok: bool  # True if the tool worked
    tool_name: str  # name of the tool
    read_only: bool  # True if the tool only reads data
    data: dict[str, Any] = Field(default_factory=dict)  # data returned by the tool
    error: str | None = None  # error message if it failed
