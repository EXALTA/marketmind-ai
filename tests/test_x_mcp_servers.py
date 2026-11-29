"""Step 3: the four MCP servers over a real stdio MCP session (skipped if no MCP server library)."""

import pytest

pytest.importorskip("mcp")

from marketmind.x_toolclient import MCPClient
from mcp_servers.x_base import build


@pytest.fixture(scope="module")
def client():
    return MCPClient()


def test_servers_expose_typed_tools_with_read_write_hints():
    import asyncio
    server = build("action", "action")
    tools = asyncio.run(server.list_tools())
    names = {t.name for t in tools}
    assert names == {"publish_post", "save_lead"}
    for t in tools:
        hints = t.annotations
        read_only = getattr(hints, "read_only_hint", None)
        read_only = getattr(hints, "readOnlyHint", read_only)
        assert read_only is False


def test_knowledge_over_stdio(client):
    r = client.call("search_knowledge", {"query": "ALOHA payback", "top_k": 2})
    assert r["ok"] and "ALOHA" in r["data"][0]["text"]


def test_engine_over_stdio(client):
    r = client.call("check_claims", {"drafts": [{"channel": "WhatsApp", "text": "99% off"}], "channels": ["WhatsApp"]})
    assert r["ok"] and r["data"]["issues"]


def test_action_server_refuses_without_token(client):
    r = client.call("publish_post", {"run_id": "x", "payload": {"a": 1}, "approval_token": {}})
    assert not r["ok"] and "not approved" in r["error"]


def test_bad_arguments_are_structured_errors(client):
    r = client.call("get_passage", {})
    assert r["ok"] is False
