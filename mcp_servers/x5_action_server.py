"""Action server - the only tools that change the world; each needs an approval token for the exact payload."""

from mcp_servers.x_base import build, run

server = build("action", "action")

if __name__ == "__main__":
    run(server)
