"""How agents reach their tools.

backend "mcp"   (default for demos and docker): real MCP sessions to the four servers.
                 stdio during development (servers start as child processes, kept open),
                 HTTP inside Docker when MCP_<SERVER>_URL is set, e.g. MCP_KNOWLEDGE_URL=http://knowledge:8101/mcp
backend "local" (tests and CI): calls the same x_tools functions in-process - identical inputs and outputs.

Choose with config `tools.backend` or env MARKETMIND_TOOLS=local|mcp.
"""

from __future__ import annotations

import asyncio
import atexit
import json
import os
import sys
import threading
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
    """One long-lived task per server opens the MCP session, serves calls from a queue and closes the
    session in the same task (clean shutdown). Runs on a background event loop thread."""
    name = "mcp"

    def __init__(self):
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True).start()
        self._queues: dict[str, asyncio.Queue] = {}
        self._tasks: list[asyncio.Future] = []
        atexit.register(self.close)

    def _open(self, server: str):
        from mcp import ClientSession
        url = os.getenv(f"MCP_{server.upper()}_URL")
        if url:
            try:
                from mcp.client.streamable_http import streamablehttp_client as http_client
            except ImportError:
                from mcp.client.streamable_http import streamable_http_client as http_client
            return http_client(url), ClientSession
        from mcp import StdioServerParameters
        from mcp.client.stdio import stdio_client
        env = {**os.environ, "PYTHONPATH": str(PROJECT_DIR)}
        params = StdioServerParameters(command=sys.executable, args=["-m", SERVER_MODULES[server]],
                                       cwd=str(PROJECT_DIR), env=env)
        return stdio_client(params), ClientSession

    async def _worker(self, server: str, queue: asyncio.Queue) -> None:
        transport, session_cls = self._open(server)
        try:
            async with transport as streams, session_cls(streams[0], streams[1]) as session:
                await session.initialize()
                while True:
                    item = await queue.get()
                    if item is None:  # shutdown
                        return
                    tool, args, future = item
                    try:
                        future.set_result(await session.call_tool(tool, args))
                    except Exception as error:
                        future.set_exception(error)
        except Exception as error:  # session could not start: fail every waiting call with a clear error
            while not queue.empty():
                item = queue.get_nowait()
                if item is not None and not item[2].done():
                    item[2].set_exception(error)
            self._queues.pop(server, None)
            raise

    async def _call(self, tool: str, args: dict) -> dict:
        server = TOOLS[tool].server
        if server not in self._queues:
            self._queues[server] = asyncio.Queue()
            self._tasks.append(asyncio.ensure_future(self._worker(server, self._queues[server])))
        future = self._loop.create_future()
        await self._queues[server].put((tool, args, future))
        result = await future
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

    def close(self) -> None:
        async def _shutdown():
            for queue in list(self._queues.values()):
                await queue.put(None)
            if self._tasks:
                await asyncio.wait(self._tasks, timeout=5)
        try:
            asyncio.run_coroutine_threadsafe(_shutdown(), self._loop).result(timeout=8)
        except Exception:
            pass
        self._queues.clear()


@lru_cache(maxsize=2)
def _client(kind: str):
    return MCPClient() if kind == "mcp" else LocalClient()


def get_client():
    kind = os.getenv("MARKETMIND_TOOLS") or (load_config().get("tools_backend") or "local")
    return _client(kind)
