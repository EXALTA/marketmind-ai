# Submission checklist - guide requirement -> where it is

| Minimum bar area | Built in | Evidence for the review |
|---|---|---|
| Retrieval | `x1_ingest.py`, `x3_retrieval.py` (BM25 + vectors, RRF, reranker, multi-query, passage ids) | `python -m eval.retrieval.x3_recall_at_k` -> Recall@5 on 32 queries before/after one change |
| Tools and MCP | `mcp_servers/` (4 servers), `x_tools.py` (typed, read/write, structured errors) | tool list with schemas (STEP3_README), `tests/test_x_tools.py` (one test per tool), `tests/test_x_mcp_servers.py` |
| Orchestration | `x4_graph.py` (typed state, conditional edges, critic loop, SQLite checkpointer) | `python -m marketmind.x4_cli diagram`; live resume demo (`MARKETMIND_CRASH_AT=copywriter`, then `resume`) |
| Memory | `x4_memory.py`, `docs/memory_policy.md` | memory policy page; `python -m eval.memory.x4_memory_compare` |
| Planning | planner + `_ground_or_replan` + ReAct (`x4_react.py`) | trace/event with a replan (brief with an unknown product) |
| Multi-agent | researcher, strategist, copywriter, critic, publisher; typed hand-offs; single-agent baseline | E1 (`eval/experiments/e1_architecture.yaml`) |
| Improvement | `x4_reflexion.py` | held-out before/after playbook (E3), the frozen playbook, one rejected lesson + reason |
| Evaluation and monitoring | `eval/x6_checker.py`, `eval/x6_judge.py`, golden set, traces, Grafana | evaluation report, judge kappa (20+ human labels), dashboard screenshot |
| Human control and hooks | `x5_approval.py`, `x6_hooks.py`, approval screen | live demo: edit invalidates earlier approval |
| Security | `x6_guardrails.py`, `docs/threat_model.md`, `eval/redteam/` | attack success defences off vs on, false-block rate (E2) |
| Deployment | `x7_app.py` (streaming), `docker-compose.yml`, `x_config.yaml`, CI eval gate, alert | clean-machine install, one failed CI run explained, alert firing |

## Still to be done by the team (cannot be done by the builder)
- [ ] Fill team roles in `CONTRIBUTIONS.md` and keep it updated.
- [ ] Role 1 writes and verifies **40+ held-out cases** (`eval/golden/heldout/`) and the **final red-team suite**.
- [ ] Role 1 verifies the 32 retrieval labels (`eval/retrieval/queries.jsonl`, set `verified: true`).
- [ ] Two people label 20+ drafts for judge calibration (`python -m eval.x6_judge export`, then `calibrate`).
- [ ] Review Reflexion lessons: approve some, reject at least one with a reason, then freeze.
- [ ] Run E1-E4 with the real model (E3 three times on held-out), fill `docs/evaluation_report_template.md`.
- [ ] One failed CI run with an explanation (see STEP7_README).
- [ ] Redraw the architecture by hand for the slides (`docs/architecture.md` is the reference).
- [ ] Slides (`docs/slides_outline.md`) and a backup demo recording.
- [ ] Revoke the old OpenRouter key that was once in `.env.example`; use a new key only in `.env`.
- [ ] Do not include API keys, private data or material you cannot redistribute (real leads stay local).
