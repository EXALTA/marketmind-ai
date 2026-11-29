"""Records server - past campaigns and leads, contact details masked (read only)."""

from mcp_servers.x_base import build, run

server = build("records", "records")

if __name__ == "__main__":
    run(server)
