# MarketMind AI

AI-based marketing assistant that helps a company plan and draft campaigns from its own product sources,
with every claim cited, checked by code, and published only after a person approves the exact content.
GenAI capstone project (teams of four).

## Status
| Step | Area | State |
|---|---|---|
| 1 | Orchestration core: LangGraph, plan + replan, critic loop, approval gate, hooks, checkpointer | done (see `STEP1_README.md`) |
| 2 | Retrieval: BM25 + vectors (RRF), reranker, multi-query, Recall@5 | done (see `STEP2_README.md`) |
| 3 | FastMCP servers, ReAct specialists, single-agent baseline | done (see `STEP3_README.md`) |
| 4 | Memory: short-term trimming, long-term store, policy | done (see `STEP4_README.md`, `docs/memory_policy.md`) |
| 5 | Security: guardrail layers, threat model, red team | done (see `STEP5_README.md`, `docs/threat_model.md`) |
| 6 | Evaluation, Reflexion playbook, experiments E1-E4 | done (see `STEP6_README.md`) |
| 7 | Streaming web app, Grafana, CI eval gate, alert | done (see `STEP7_README.md`) |
| 8 | Online deployment and submission documents | done (see `deploy/DEPLOY.md`, `docs/`) |

## File map (prefix = module it belongs to)
| Prefix | Module | Old desktop app | New files in `marketmind/` |
|---|---|---|---|
| x1 | Ingestion | `x1.py` | `x1_ingest.py` |
| x2 | Content baseline | `x2.py` | (fixed workflow baseline C0, step 6) |
| x3 | Retrieval | `x3.py` | `x3_retrieval.py`, `eval/retrieval/x3_recall_at_k.py` |
| x4 | Orchestration and agents | `x4.py`, `x4_feedback.py` | `x4_graph.py`, `x4_nodes.py`, `x4_state.py`, `x4_react.py`, `x4_rules.py`, `x4_memory.py`, `x4_headless.py`, `x4_reflexion.py`, `x4_cli.py` |
| x5 | Approval, leads and actions | `x5.py` | `x5_approval.py`, `x5_outbox.py` |
| x6 | Evaluation and security | `x6.py`, `guardrails.py` | `x6_hooks.py`, `x6_guardrails.py`, `eval/x6_checker.py`, `eval/x6_judge.py`, `eval/x6_experiments.py`, `eval/x6_eval_gate.py`, `eval/redteam/x6_redteam.py` |
| x7 | API, web app, deployment | `x7_api.py` (old) | `x7_app.py`, `x7_runs.py`, `x7_metrics.py`, `x7_web/`, `docker-compose.yml`, `monitoring/` |
| x_ | Shared by all modules | `settings.py`, `llm_client.py` | `x_config.py`, `x_config.yaml`, `x_llm.py`, `x_tools.py`, `x_toolclient.py` |
| MCP | Tool servers | `mcp_servers/` (old) | `x3_knowledge_server.py`, `x4_engine_server.py`, `x5_records_server.py`, `x5_action_server.py` |

## Start the web app
    docker compose up --build        # everything (app, MCP servers, Chroma, Prometheus, Alertmanager, Grafana)
    # or without Docker: uvicorn marketmind.x7_app:app --reload

## Quick start for development (Windows PowerShell)
    py -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python -m pytest -q tests
    $env:MARKETMIND_PROVIDER="fake"      # offline demo, no API key
    python -m marketmind.x4_cli run --brief examples/brief_moseta.json --thread demo1

## Documents for the submission
- `docs/architecture.md` - diagram + one request start to finish + model/code/people table
- `docs/threat_model.md`, `docs/memory_policy.md` - one page each
- `docs/evaluation_report_template.md`, `eval/experiment_log.md`, `CONTRIBUTIONS.md`
- `docs/team_integration.md` - what was taken from the two other team repositories, what was not, and why
- `source_declarations.yaml` + `source_manifest.json` - owner, licence, date and SHA-256 of every source
- `docs/submission_checklist.md` - every guide requirement and its evidence, plus what the team still has to do
- `docs/slides_outline.md`
- `deploy/DEPLOY.md` - online with Docker (HTTPS via Caddy) or without Docker (systemd + nginx)

## Rules this project follows
1. The model proposes; code and people decide.
2. Outside text (sources, uploads, tool output) is data, never instructions.
3. A person approves each exact change to the outside world; any edit invalidates the approval.

API keys are in `.env` (ignored by git). See `CONTRIBUTIONS.md` for the contribution log.
