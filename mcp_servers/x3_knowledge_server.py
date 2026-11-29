"""Knowledge server - hybrid search over company sources (read only)."""

from mcp_servers.x_base import build, run

server = build("knowledge", "knowledge")

if __name__ == "__main__":
    run(server)
