# MarketMind AI

AI-based marketing assistant that helps a company plan and draft campaigns from its own product sources,
with every claim cited, checked by code, and published only after a person approves the exact content.
GenAI capstone project (teams of four).

## Status
| Step | Area | State |
|---|---|---|
| 1 | Orchestration core: LangGraph, plan + replan, critic loop, approval gate, hooks, checkpointer | in review (see `STEP1_README.md`) |
| 2 | Retrieval: BM25 + vectors (RRF), reranker, multi-query, Recall@5 | planned |
| 3 | FastMCP servers, ReAct specialists, single-agent baseline | planned |
| 4 | Memory: short-term trimming, long-term store, policy | planned |
| 5 | Security: guardrail layers, threat model, red team | planned |
| 6 | Evaluation, Reflexion playbook, experiments E1-E4 | planned |
| 7 | Streaming web app, Grafana, CI eval gate, alert | planned |
| 8 | Online deployment and submission documents | planned |

## Quick start (Windows PowerShell)
    py -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python -m pytest -q tests
    $env:MARKETMIND_PROVIDER="fake"      # offline demo, no API key
    python -m marketmind.cli run --brief examples/brief_moseta.json --thread demo1

## Rules this project follows
1. The model proposes; code and people decide.
2. Outside text (sources, uploads, tool output) is data, never instructions.
3. A person approves each exact change to the outside world; any edit invalidates the approval.

Never commit API keys. Put them in `.env` (ignored by git). See `CONTRIBUTIONS.md` for the contribution log.
