"""Shared builder for the four MCP servers.

Works with the standalone `fastmcp` package (guide default), `mcp` 1.x (mcp.server.fastmcp.FastMCP)
or `mcp` 2.x (mcp.server.mcpserver.MCPServer). Every tool comes from marketmind.x_tools, so the
server, the in-process client and the tests all run the same typed, tested code.

Run one server:
    python -m mcp_servers.x3_knowledge_server                      # stdio (development)
    python -m mcp_servers.x3_knowledge_server --http --port 8101   # HTTP (inside Docker)
"""

from __future__ import annotations

import argparse
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # so the server can import marketmind and guardrails when started as a module

from mcp.types import ToolAnnotations  # noqa: E402
from pydantic_core import PydanticUndefined  # noqa: E402

from marketmind.x_tools import TOOLS, execute  # noqa: E402

try:
    from fastmcp import FastMCP as _Server
    FLAVOUR = "fastmcp"
except ImportError:
    try:
        from mcp.server.fastmcp import FastMCP as _Server
        FLAVOUR = "mcp1"
    except ImportError:
        from mcp.server.mcpserver import MCPServer as _Server
        FLAVOUR = "mcp2"


def _make_fn(spec):  # a function whose signature is the tool's typed fields, so MCP publishes a proper schema
    def fn(**kwargs):
        return execute(spec.name, {k: v for k, v in kwargs.items() if v is not None})
    params, annotations = [], {}
    for name, field in spec.args.model_fields.items():
        default = None if field.default is PydanticUndefined else field.default
        if field.is_required():
            default = inspect.Parameter.empty
        params.append(inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, default=default,
                                        annotation=field.annotation))
        annotations[name] = field.annotation
    fn.__signature__ = inspect.Signature(params, return_annotation=dict)
    fn.__annotations__ = {**annotations, "return": dict}
    fn.__name__, fn.__doc__ = spec.name, spec.description
    return fn


def build(server_name: str, group: str):
    server = _Server(f"marketmind-{server_name}")
    for spec in TOOLS.values():
        if spec.server != group:
            continue
        annotations = ToolAnnotations.model_validate({
            "title": spec.name, "readOnlyHint": spec.access == "read",
            "destructiveHint": spec.access == "write", "idempotentHint": spec.access == "read",
            "openWorldHint": False})
        server.tool(name=spec.name, description=f"[{spec.access}] {spec.description}",
                    annotations=annotations)(_make_fn(spec))
    return server


def run(server) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--http", action="store_true")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8100)
    args = parser.parse_args()
    if not args.http:
        server.run()  # stdio
    elif FLAVOUR == "fastmcp":
        server.run(transport="http", host=args.host, port=args.port)
    elif FLAVOUR == "mcp1":
        server.settings.host, server.settings.port = args.host, args.port
        server.run(transport="streamable-http")
    else:
        server.run(transport="streamable-http", host=args.host, port=args.port)
