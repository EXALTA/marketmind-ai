# MarketMind AI — Full Capstone

## Module map

| Module | File | Purpose                                         | Guide layer |
|---     |---   |---                                              |
| X1 | `x1.py` | Company/product ingestion                        | Ingestion |
| X2 | `x2.py` | Grounded content baseline                        | Intelligence baseline |
| X3 | `x3.py` | Hybrid retrieval and source metadata             | Retrieval |
| X4 | `x4.py` | Campaign planner and local Qwen3 generation      | Planning + intelligence |
| X4.1 | `x4_feedback.py` | Human correction and approved lessons | Memory + improvement |
| X5 | `x5.py`     | Lead capture and qualification                   | Records + recommendation |
| X6 | `x6.py`     | Golden set, red team and guardrail checks        | Evaluation + security |
| X7 | `x7_api.py` | FastAPI service                              | Deployment |

## Shared architecture files

- `schemas.py`: typed request, approval, source and feedback contracts.
- `llm_client.py`: provider-neutral Ollama/OpenRouter client. Secrets are environment variables only.
- `guardrails.py`: deterministic input injection, PII and output claim checks.
- `memory_store.py`: approved lesson storage.
- `agents.py`: strategy, content, lead and compliance specialist contracts.
- `orchestrator.py`: transparent plan/execute/review baseline; later replaceable by LangGraph.
- `mcp_servers/`: narrow knowledge, records and mock-action boundaries.

## Build order

1. Create clean company knowledge with X1.
2. Build and inspect X3 retrieval; repair mixed or stale sources.
3. Generate a Qwen3 draft in X4.
4. Review it in X4.1; only approved lessons enter future prompts.
5. Capture a lead in X5; prepare an exact payload before saving.
6. Generate the 60-case golden set and 30-case red-team set in X6.
7. Run evaluation before changing prompts or lessons.
8. Start X7 locally with FastAPI.
9. Add Docker Compose and Prometheus after the local API works.

## Final capstone evidence to collect

- Architecture diagram and one complete request trace.
- Single-agent baseline versus specialist team.
- Recall@5 before and after retrieval changes.
- Golden-set development versus held-out scores.
- Human feedback lesson before and after comparison.
- Red-team attack success with guardrails off and on.
- Exact approval payload and rejected/edit/approve demonstration.
- FastAPI clean-machine startup and one CI evaluation gate.

## Safety boundary

No module sends social posts, WhatsApp messages, email or CRM writes to a real external system. The action server is mock-only until a later, explicit approval-gate implementation.

