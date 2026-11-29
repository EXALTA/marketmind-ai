"""How agents reach their tools.

backend "mcp"   (default for demos and docker): real MCP sessions to the four servers.
                 stdio during development (servers start as child processes, kept open),
                 HTTP inside Docker when MCP_<SERVER>_URL is set, e.g. MCP_KNOWLEDGE_URL=http://knowledge:8101/mcp
backend "local" (tests and CI): calls the same x_tools functions in-process - identical inputs and outputs.

Choose with config `tools.backend` or env MARKETMIND_TOOLS=local|mcp.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from contextlib import AsyncExitStack
from functools import lru_cache

from .x_config import PROJECT_DIR, load_config
from .x_tools import TOOLS, execute

SERVER_MODULES = {"knowledge": "mcp_servers.x3_knowledge_server", "engine": "mcp_servers.x4_engine_server",
                  "records": "mcp_servers.x5_records_server", "action": "mcp_servers.x5_action_server"}


class LocalClient:
    name = "local"

    def call(self, tool: str, args: dict) -> dict:
        return execute(tool, args)


class MCPClient:
    """Keeps one MCP session per server open on a background event loop."""
    name = "mcp"

    def __init__(self):
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True).start()
        self._sessions: dict[str, object] = {}
        self._stack = AsyncExitStack()
        self._lock = asyncio.Lock()

    async def _session(self, server: str):
        async with self._lock:
            if server in self._sessions:
                return self._sessions[server]
            from mcp import ClientSession
            url = os.getenv(f"MCP_{server.upper()}_URL")
            if url:
                try:
                    from mcp.client.streamable_http import streamablehttp_client as http_client
                except ImportError:
                    from mcp.client.streamable_http import streamable_http_client as http_client
                streams = await self._stack.enter_async_context(http_client(url))
            else:
                from mcp import StdioServerParameters
                from mcp.client.stdio import stdio_client
                env = {**os.environ, "PYTHONPATH": str(PROJECT_DIR)}
                params = StdioServerParameters(command=sys.executable, args=["-m", SERVER_MODULES[server]],
                                               cwd=str(PROJECT_DIR), env=env)
                streams = await self._stack.enter_async_context(stdio_client(params))
            session = await self._stack.enter_async_context(ClientSession(streams[0], streams[1]))
            await session.initialize()
            self._sessions[server] = session
            return session

    async def _call(self, tool: str, args: dict) -> dict:
        session = await self._session(TOOLS[tool].server)
        result = await session.call_tool(tool, args)
        content = getattr(result, "content", None) or []
        text = getattr(content[0], "text", "") if content else ""
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"ok": False, "error": f"server returned non-JSON output: {text[:200]}"}

    def call(self, tool: str, args: dict) -> dict:
        if tool not in TOOLS:
            return {"ok": False, "error": f"unknown tool '{tool}'"}
        future = asyncio.run_coroutine_threadsafe(self._call(tool, args), self._loop)
        try:
            return future.result(timeout=120)
        except Exception as error:  # server crash, timeout, transport error -> structured error, never a crash
            return {"ok": False, "error": f"MCP call failed: {type(error).__name__}: {error}"}


@lru_cache(maxsize=2)
def _client(kind: str):
    return MCPClient() if kind == "mcp" else LocalClient()


def get_client():
    kind = os.getenv("MARKETMIND_TOOLS") or (load_config().get("tools_backend") or "local")
    return _client(kind)
