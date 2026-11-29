# Step 3 - MCP tools, ReAct specialists, single-agent baseline

Minimum bar: **Tools and MCP**, **Multi-agent** (and ReAct inside specialists for **Planning**).

## Four MCP servers (`mcp_servers/`)
| Server | File | Tools | Access |
|---|---|---|---|
| knowledge | `x3_knowledge_server.py` | search_knowledge, get_passage | read |
| engine (rules + calculators) | `x4_engine_server.py` | check_claims, channel_limit, score_lead | read |
| records | `x5_records_server.py` | past_campaigns, list_leads (contacts masked) | read |
| action | `x5_action_server.py` | publish_post, save_lead | **write** (each needs an approval token for the exact payload) |

- Typed inputs (pydantic) published as JSON schemas; read/write marked with MCP tool annotations.
- Errors come back as `{"ok": false, "error": ...}` instead of crashing (bad args, missing ids, no approval).
- All servers share `marketmind/x_tools.py`, so the MCP path and the in-process test path run the same code.
- Works with `fastmcp` (guide default) or the official `mcp` SDK 1.x / 2.x.

Run a server by itself:

    python -m mcp_servers.x3_knowledge_server                     # stdio
    python -m mcp_servers.x3_knowledge_server --http --port 8101  # HTTP (docker)

## Who may use which tool (`marketmind/x_config.yaml` -> tools)
researcher: search_knowledge, get_passage · strategist: past_campaigns · copywriter: check_claims,
channel_limit, get_passage · critic: check_claims · publisher: publish_post · lead_agent: score_lead,
list_leads, save_lead. The pre-tool hook refuses anything else (tested).

## Agents
- `marketmind/x4_react.py`: ReAct loop (think -> one tool -> observe -> ... -> final), max 4 steps.
  The researcher can only cite passages that actually came back from a tool.
- Supervisor/planner + specialists: researcher (ReAct), strategist (reads past campaigns),
  copywriter (ReAct, checks its own drafts), critic (rules engine), action agent + publisher.
  Typed hand-off messages are stored in `state["handoffs"]`.
- Baselines for experiment E1 with the same tools, model and budget:
  `--architecture single` (one ReAct agent with all read tools) and
  `--architecture workflow` (C0: one fixed search + one writing prompt, no agent decisions).

## Try it
    python -m pytest -q tests
    $env:MARKETMIND_PROVIDER="fake"
    python -m marketmind.x4_cli run --brief examples/brief_moseta.json --thread t3 --tools mcp
    python -m marketmind.x4_cli run --brief examples/brief_moseta.json --thread t3s --architecture single

Note: the guide lists langchain-mcp-adapters as the default loader. This project uses the official MCP
client directly (`marketmind/x_toolclient.py`) because our agents call tools through our own hooks
(permission, budget, trace); the behaviour is the same and it is tested over a real stdio session.
