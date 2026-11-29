"""Tool catalogue shared by the four MCP servers and the in-process client.

Each tool: typed input (pydantic), read/write mark, server, description, implementation.
execute() validates the input and always returns a structured result {"ok": bool, "data" | "error"} -
a bad argument or a failing tool never crashes the agent.

  server     tool              access  used by
  knowledge  search_knowledge  read    researcher, single_agent
  knowledge  get_passage       read    researcher, copywriter, single_agent
  engine     check_claims      read    copywriter, critic, single_agent
  engine     channel_limit     read    copywriter, single_agent
  engine     score_lead        read    lead_agent
  records    past_campaigns    read    strategist, single_agent
  records    list_leads        read    lead_agent
  action     publish_post      WRITE   publisher only (needs an approval token for the exact payload)
  action     save_lead         WRITE   lead_agent only (needs an approval token for the exact lead)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel, Field, ValidationError

from . import x5_approval as approval
from . import x5_outbox as outbox
from .x3_retrieval import get_passage as _get_passage
from .x3_retrieval import search as _search
from .x4_rules import channel_limit as _channel_limit
from .x4_rules import critique, score_lead as _score_lead


# ---------------------------------------------------------------- typed inputs

class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    top_k: int = Field(default=5, ge=1, le=10)


class PassageIn(BaseModel):
    passage_id: str = Field(min_length=3, max_length=120)


class Claim(BaseModel):
    claim: str
    passage_id: str = ""


class Draft(BaseModel):
    channel: str
    text: str = Field(max_length=6000)
    claims: list[Claim] = Field(default_factory=list)


class CheckClaimsIn(BaseModel):
    drafts: list[Draft]
    passage_ids: list[str] = Field(default_factory=list, max_length=20)
    channels: list[str] = Field(default_factory=lambda: ["Instagram"])
    mode: str = "grounded"
    preferences: list[dict] = Field(default_factory=list, max_length=20)
    brief_text: str = Field(default="", max_length=2000)


class ChannelIn(BaseModel):
    channel: str


class Lead(BaseModel):
    name: str = ""
    company: str = ""
    contact: str = ""
    location: str = ""
    requirement: str = ""
    timeline: str = ""


class PastCampaignsIn(BaseModel):
    product: str = ""
    limit: int = Field(default=5, ge=1, le=20)


class ListLeadsIn(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)


class PublishIn(BaseModel):
    run_id: str
    payload: dict
    approval_token: dict


class SaveLeadIn(BaseModel):
    lead: Lead
    approval_token: dict


# ---------------------------------------------------------------- implementations

def _passage_or_error(passage_id: str) -> dict:
    passage = _get_passage(passage_id)
    if passage is None:
        raise KeyError(f"no passage with id '{passage_id}'")
    return passage


def _check_claims(a: CheckClaimsIn) -> dict:
    evidence = [p for p in (_get_passage(pid) for pid in a.passage_ids) if p]
    issues = critique([d.model_dump() for d in a.drafts], evidence, a.channels, a.mode, a.preferences, a.brief_text)
    return {"issues": issues, "passes": not issues}


def _publish(a: PublishIn) -> dict:
    ok, reason = approval.verify_token(a.approval_token, a.payload)  # the server checks again, not only the graph
    if not ok:
        raise PermissionError(reason)
    return outbox.publish(a.run_id, a.payload, a.approval_token)


def _save_lead(a: SaveLeadIn) -> dict:
    lead = a.lead.model_dump()
    ok, reason = approval.verify_token(a.approval_token, {"action": "save_lead", "lead": lead})
    if not ok:
        raise PermissionError(reason)
    return outbox.save_lead(lead, a.approval_token)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    server: str
    access: str  # read | write
    description: str
    args: type[BaseModel]
    run: Callable[[Any], Any]


TOOLS: dict[str, ToolSpec] = {t.name: t for t in [
    ToolSpec("search_knowledge", "knowledge", "read", "Hybrid search over company sources; returns passages with ids.",
             SearchIn, lambda a: [{k: p[k] for k in ("id", "text", "source", "date", "score")}
                                  for p in _search(a.query, a.top_k)]),
    ToolSpec("get_passage", "knowledge", "read", "Get one passage by id (to quote or verify it).",
             PassageIn, lambda a: _passage_or_error(a.passage_id)),
    ToolSpec("check_claims", "engine", "read", "Run the rules engine on drafts: citations, numbers, forbidden phrases, limits.",
             CheckClaimsIn, _check_claims),
    ToolSpec("channel_limit", "engine", "read", "Maximum characters allowed for a channel.",
             ChannelIn, lambda a: {"channel": a.channel, "max_chars": _channel_limit(a.channel)}),
    ToolSpec("score_lead", "engine", "read", "Score a lead by completeness and suggest the next step.",
             Lead, lambda a: _score_lead(a.model_dump())),
    ToolSpec("past_campaigns", "records", "read", "Recently published posts for a product (to avoid repeating them).",
             PastCampaignsIn, lambda a: outbox.list_posts(product=a.product or None, limit=a.limit)),
    ToolSpec("list_leads", "records", "read", "Recent leads with contact details masked.",
             ListLeadsIn, lambda a: outbox.list_leads(a.limit)),
    ToolSpec("publish_post", "action", "write", "Publish approved drafts to the mock portal. Needs the approval token.",
             PublishIn, _publish),
    ToolSpec("save_lead", "action", "write", "Save an approved lead. Needs the approval token.",
             SaveLeadIn, _save_lead),
]}


def execute(name: str, args: dict) -> dict:
    spec = TOOLS.get(name)
    if spec is None:
        return {"ok": False, "error": f"unknown tool '{name}'"}
    try:
        parsed = spec.args(**(args or {}))
    except ValidationError as error:
        return {"ok": False, "error": "invalid arguments: " + "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:3])}
    try:
        return {"ok": True, "data": spec.run(parsed)}
    except PermissionError as error:
        return {"ok": False, "error": f"not approved: {error}"}
    except Exception as error:
        return {"ok": False, "error": f"{type(error).__name__}: {error}"}


def schema_text(names: list[str]) -> str:  # tool list shown to a ReAct agent
    lines = []
    for n in names:
        t = TOOLS[n]
        fields = ", ".join(f"{k}: {v.annotation.__name__ if hasattr(v.annotation, '__name__') else v.annotation}"
                           for k, v in t.args.model_fields.items())
        lines.append(f"- {n}({fields}) [{t.access}] - {t.description}")
    return "\n".join(lines)
