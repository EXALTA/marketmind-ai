# Step 1 - Orchestration core (LangGraph)

What this step adds (minimum bar: Orchestration, Planning, Human control and hooks):
- `marketmind/x_config.yaml`  one versioned config: model IDs, temperatures, budgets, six-slot prompts
- `marketmind/x4_x4_graph.py`     LangGraph graph: typed state, conditional edges, critic self-correction loop,
                            `interrupt()` approval gate, SQLite checkpointer (stop and resume)
- `marketmind/x4_nodes.py`     planner (model proposes, code validates), researcher (replans when evidence
                            contradicts the plan), strategist, copywriter, code-based critic, action agent,
                            approval logic, publisher, output guard
- `marketmind/x5_approval.py`  approval token = HMAC over the payload hash; any edit invalidates it
- `marketmind/x6_hooks.py`     pre-tool permission + budget check, post-tool trace with personal data scrubbed
- `marketmind/x5_outbox.py`    mock publishing portal (own SQLite DB); nothing is sent to real networks

## Install (Windows PowerShell, inside the project folder)
    py -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt

## Test
    python -m pytest -q tests

## Demo (offline, no API key)
    $env:MARKETMIND_PROVIDER="fake"
    python -m marketmind.x4_cli run --brief examples/brief_moseta.json --thread demo1
    python -m marketmind.x4_cli edit --thread demo1 --channel WhatsApp --text "Hi! Want a free consultation on MOSETA Solar AC? Reply YES."
    python -m marketmind.x4_cli decide --thread demo1 --decision approve --reviewer AV

## Crash and resume demo
    $env:MARKETMIND_CRASH_AT="copywriter"
    python -m marketmind.x4_cli run --brief examples/brief_moseta.json --thread crash1     # stops on purpose
    Remove-Item Env:MARKETMIND_CRASH_AT
    python -m marketmind.x4_cli resume --thread crash1                                     # continues from the checkpoint

## Real model
    $env:MARKETMIND_PROVIDER="openrouter"
    $env:OPENROUTER_API_KEY="<new key>"      # never put the key in a file you submit
    python -m marketmind.x4_cli run --brief examples/brief_moseta.json --thread real1

## Graph diagram for the report
    python -m marketmind.x4_cli diagram     # paste the output into https://mermaid.live
