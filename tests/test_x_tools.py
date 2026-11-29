"""Step 3: one test per tool (typed inputs, structured errors, read/write rules)."""

from marketmind import x5_approval as approval
from marketmind.x_tools import TOOLS, execute


def test_every_tool_is_marked_read_or_write_and_write_tools_are_action_only():
    assert all(t.access in ("read", "write") for t in TOOLS.values())
    assert {t.name for t in TOOLS.values() if t.access == "write"} == {"publish_post", "save_lead"}
    assert all(t.server == "action" for t in TOOLS.values() if t.access == "write")


def test_search_knowledge():
    r = execute("search_knowledge", {"query": "Moto pi ODS price", "top_k": 3})
    assert r["ok"] and "Moto pi ODS" in r["data"][0]["text"] and len(r["data"]) == 3


def test_search_knowledge_rejects_bad_args():
    r = execute("search_knowledge", {"query": "x", "top_k": 50})
    assert not r["ok"] and r["error"].startswith("invalid arguments")


def test_get_passage():
    pid = execute("search_knowledge", {"query": "ALOHA"})["data"][0]["id"]
    assert execute("get_passage", {"passage_id": pid})["data"]["id"] == pid
    assert not execute("get_passage", {"passage_id": "missing:id"})["ok"]


def test_check_claims():
    r = execute("check_claims", {"drafts": [{"channel": "WhatsApp", "text": "Guaranteed savings of 90%!"}],
                                 "channels": ["WhatsApp"]})
    assert r["ok"] and not r["data"]["passes"] and any("90%" in i for i in r["data"]["issues"])


def test_channel_limit():
    assert execute("channel_limit", {"channel": "WhatsApp"})["data"]["max_chars"] == 700


def test_score_lead():
    r = execute("score_lead", {"name": "A", "contact": "0000000000", "requirement": "AC", "location": "Pune"})
    assert r["data"]["score"] == 100


def test_past_campaigns_and_publish_post_need_approval():
    payload = {"action": "publish_draft", "run_id": "t1", "product": "Tool Test AC",
               "drafts": [{"channel": "WhatsApp", "text": "Hello", "claims": []}]}
    refused = execute("publish_post", {"run_id": "t1", "payload": payload, "approval_token": {}})
    assert not refused["ok"] and "not approved" in refused["error"]
    token = approval.issue_token(payload, "AV")
    assert execute("publish_post", {"run_id": "t1", "payload": payload, "approval_token": token})["ok"]
    past = execute("past_campaigns", {"product": "Tool Test AC"})["data"]
    assert past and past[0]["text"] == "Hello"


def test_save_lead_and_list_leads_masks_contact():
    lead = {"name": "Test", "company": "X", "contact": "0000012345", "location": "Pune", "requirement": "AC",
            "timeline": ""}
    assert not execute("save_lead", {"lead": lead, "approval_token": {}})["ok"]
    token = approval.issue_token({"action": "save_lead", "lead": lead}, "AV")
    assert execute("save_lead", {"lead": lead, "approval_token": token})["ok"]
    listed = execute("list_leads", {"limit": 5})["data"][0]
    assert listed["contact"].endswith("45") and "00000123" not in listed["contact"]
