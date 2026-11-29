"""Engine server - rules and calculators in plain tested code (read only)."""

from mcp_servers.x_base import build, run

server = build("engine", "engine")

if __name__ == "__main__":
    run(server)
