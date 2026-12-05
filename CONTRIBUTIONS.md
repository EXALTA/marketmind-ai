# Contribution log

The guide asks for this from day one: one line per piece of work, and where AI coding tools were used.
Problem framing, design decisions, evaluation and interpretation are the team's. This repository
(EXALTA/marketmind-ai) is the standby / integration copy; the team's main submission repository is
BabutaAniket/MarketMind_AI.

## Roles
1. Product and evaluation lead: Dr Ashutosh Verma
2. Knowledge, memory and tools engineer: Damini Shrawan
3. Agents and orchestration engineer: Kisalaya Pathak
4. Control, security and deployment engineer: Aniket (team leader)

## Log

"AI" means Claude (Anthropic) was used as a coding assistant: it drafted code and documents; the member ran,
tested, reviewed and decided what to keep. Commits authored by `claude` in the history are those drafts.

| Date | Member | Role | What was done | AI tools used? | Commit / PR |
|---|---|---|---|---|---|
| Nov 2026 | Ashutosh Verma | 1 | Version 1 desktop app (X1-X7 modules, local Qwen3 via Ollama), MOSETA as the case company, first golden and red-team sets with `eval/generate.py` | Partly (Claude for debugging `generate.py`) | legacy `x1.py`-`x7_api.py`, `eval/legacy/` |
| 2026-11-29 | Ashutosh Verma | 3 | Step 1: LangGraph graph, planner + replan, critic loop, approval gate, hooks, checkpointer | Yes (Claude) | PR #1 |
| 2026-11-29 | Ashutosh Verma | 2 | Step 2: hybrid retrieval (BM25 + vectors, RRF), cross-encoder reranker, Recall@5 | Yes (Claude) | PR #2 |
| 2026-11-29 | Ashutosh Verma | 2 | Step 3: four MCP servers, ReAct specialists, single-agent and workflow baselines | Yes (Claude) | PR #3 |
| 2026-11-29 | Ashutosh Verma | 2 | Step 4: memory store, memory policy, on/off comparison | Yes (Claude) | PR #4 |
| 2026-11-29 | Ashutosh Verma | 4 | Step 5: layered guardrails, red team, threat model | Yes (Claude) | PR #5 |
| 2026-11-29 | Ashutosh Verma | 1 | Step 6: checker, judge + kappa, Reflexion, experiments E1-E4, eval gate | Yes (Claude) | PR #6 |
| 2026-11-29 | Ashutosh Verma | 4 | Step 7: FastAPI web app, streaming, approval screen, Prometheus/Grafana, Docker, CI | Yes (Claude) | PR #7 |
| 2026-11-29 | Ashutosh Verma | 4 | Step 8: deployment guide and submission documents | Yes (Claude) | PR #8, #9 |
| 2026-11-29 | Ashutosh Verma | 1 | Eval clean-up: legacy archive, eval gate with red team and held-out, real-model workflow | Yes (Claude) | PR #10 |
| 2026-11-30 | Ashutosh Verma | 1 | Laptop set-up and testing on Windows; first real-model run (approval gate, edit invalidates approval, web app) | No | - |
| 2026-11-30 | Ashutosh Verma | 1 | Real-model evaluation runs on GitHub Actions (OpenRouter secret, E1/E2/E4, red team); found and fixed harness issues: poisoned docs not retrieved, fallback retriever in CI, unfair C1 baseline | Yes (Claude for the fixes) | PR #11-#15, #17 |
| 2026-11-30 | Ashutosh Verma | 1 | Team integration: held-out kit (template, validate, seal), source manifest, blind judge sheet, Role 4 attack sheet | Yes (Claude) | PR #16 |
| 2026-11-21 | Damini Shrawan | 2 | Source register with SHA-256, owner and licence; 12 MOSETA retrieval queries written independently of this retriever (both brought into this repo with credit) | See her repository | daminishrawan/marketing_agent_project; here `source_declarations.yaml`, `eval/retrieval/queries_damini.jsonl` |
| 2026-11-29 | Aniket | 4 | Sealed held-out manifest and blind two-labeller procedure (ideas adapted here); main submission repository and slides | See his repository | BabutaAniket/MarketMind_AI; here `eval/x6_golden.py seal`, `eval/x6_judge.py` |
| 2026-12-04 | Ashutosh Verma | 1 | Excel templates for held-out cases, red-team attacks and judge labels; dependency pin after a FastAPI release broke CI | Yes (Claude) | PR #18 |
| 2026-12-05 | Ashutosh Verma | 1 | AI-drafted standby test set (50 cases, 40 attacks), kept separate from the human held-out set and marked unverified | Yes (AI-generated content) | `eval/golden/ai_draft/` |

## Still to be logged by the team
- Held-out cases (40+): writer and verifier names.
- Final red-team suite: Role 4.
- Judge labels: the two labellers.
- Reflexion review: who approved or rejected each lesson.
- Kisalaya Pathak's work on the LangGraph workflow (main repository) - add a row.
