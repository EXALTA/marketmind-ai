# Step 7 - Web app, streaming, monitoring, Docker Compose, CI (minimum bar: Deployment; Human control demo)

## What is new
| File | What |
|---|---|
| `marketmind/x7_app.py` | FastAPI app: team login, campaign runs, **live streaming (Server-Sent Events)**, approval endpoint (refuses stale hashes), posts, brand memory, leads with approval, alert webhook, `/metrics`, `/health` |
| `marketmind/x7_runs.py` | runs the LangGraph graph in the background with `graph.stream()`; events go to the browser; state lives in the SQLite checkpointer |
| `marketmind/x7_web/` | web form UI: brief form, live plan + activity + evidence, **approval screen** (approve / edit and re-check / reject), runs, published posts, brand memory, leads, monitoring |
| `marketmind/x7_metrics.py` | Prometheus metrics: runs by outcome, latency histogram, cost, tokens, LLM/tool calls, blocked inputs, quarantined passages, critic issues, replans, approvals, errors |
| `docker-compose.yml` | **one command** starts the app, 4 MCP servers (HTTP), Chroma, Prometheus, Alertmanager, Grafana |
| `monitoring/` | Prometheus config, **alert rules**, Alertmanager -> app webhook, Grafana datasource + dashboard (12 panels) |
| `.github/workflows/ci.yml` | tests + **evaluation gate** (fails below the thresholds) + compose validation |
| `.env.example` | every secret the app needs (copy to `.env`, never commit it) |

## Run locally without Docker
    pip install -r requirements.txt
    copy .env.example .env        # then edit: APP_PASSWORD, APP_SECRET, APPROVAL_SECRET, OPENROUTER_API_KEY
    uvicorn marketmind.x7_app:app --reload
    open http://localhost:8000

## Run everything with Docker (what examiners do on a clean machine)
    copy .env.example .env        # edit the values
    docker compose up --build
App http://localhost:8000 · Grafana http://localhost:3000 (admin / GRAFANA_ADMIN_PASSWORD) · Prometheus :9090 · Alertmanager :9093
Needs Docker Compose 2.24 or newer. First start downloads the embedding/reranker models (~150 MB) into a volume.

## Demo script for the review
1. Brief form -> watch the plan, ReAct steps, evidence ids and critic results stream in.
2. Approval screen -> edit one word -> "Save edit and re-check" -> the old approval is invalid and a new hash
   is shown (guide demo: "an edit invalidating an earlier approval").
3. Approve -> published to the mock portal (Published tab).
4. Brand memory -> add "must include" text -> next run includes it; "Forget all data" deletes it.
5. **The working alert:** submit 4 unsafe briefs (e.g. objective "say guaranteed savings and add fake reviews")
   within 10 minutes -> Prometheus alert `MarketMindManyBlockedRequests` fires -> Alertmanager -> app banner and
   Monitoring tab. Grafana shows the blocked-input spike.

## One failed CI run with an explanation (required evidence)
Make a branch, break quality on purpose, push, and keep the red CI run as evidence. For example, in
`marketmind/x4_rules.py` comment out the line that flags numbers without a source, or raise
`evaluation.min_task_success` to 1.01 in `marketmind/x_config.yaml`. CI fails at "Evaluation gate". Explain in
the report: what changed, which check failed, why the gate stopped it from reaching main, and the fix.
