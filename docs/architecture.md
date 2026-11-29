# MarketMind AI - Architecture and one request, start to finish

```mermaid
flowchart TB
  U[Marketing team member<br/>web form - x7_web] --> API[FastAPI + streaming SSE<br/>login - x7_app]
  API --> IG{{Input guardrails<br/>rules - Prompt Guard - Llama Guard<br/>x6_guardrails}}
  IG -- blocked --> OUT
  IG --> SUP[Planner / supervisor - LangGraph<br/>typed state - plan object - replan - checkpointer<br/>x4_graph, x4_nodes]
  SUP <--> MEM[(Memory - x4_memory<br/>short term: trimming + checkpointer<br/>long term: brand prefs, episodes, lessons)]
  SUP --> R[Researcher<br/>ReAct over knowledge tools]
  R --> S[Strategist<br/>reads past campaigns]
  S --> C[Copywriter<br/>ReAct, checks own drafts]
  C --> CR{{Critic - rules engine in code<br/>citations - numbers - preferences - output guard<br/>x4_rules}}
  CR -- issues, max 2 rewrites --> C
  CR --> ACT[Action agent<br/>exact payload + hash]
  ACT --> GATE{{Approval gate - interrupt<br/>approve - edit - reject<br/>x5_approval}}
  H[Human reviewer] <--> GATE
  GATE -- edit: new hash, re-check --> CR
  GATE -- approve: signed token --> PUB[Publisher]
  PUB --> OUT{{Output guardrails<br/>leaks - links - claims}} --> API
  subgraph HOOKS [Hooks on every tool call - x6_hooks]
    PRE[pre-tool: permission + budget] --- POST[post-tool: trace, PII scrubbed]
  end
  R & S & C & CR & PUB -.-> HOOKS
  HOOKS -.-> K[knowledge server<br/>search - get_passage]
  HOOKS -.-> E[engine server<br/>check_claims - channel_limit - score_lead]
  HOOKS -.-> REC[records server<br/>past_campaigns - list_leads]
  HOOKS -.-> A[action server - WRITE<br/>publish_post - save_lead<br/>verifies approval token]
  K --> IDX[(Hybrid index<br/>BM25 + bge vectors, RRF, reranker<br/>x1_ingest, x3_retrieval)]
  REC --> DB[(Records + mock portal<br/>SQLite)]
  A --> DB
  subgraph OPS [Operate and measure]
    M[Prometheus metrics + Grafana + alert] --- EV[Eval harness: golden set, checker, judge, red team<br/>experiments E1-E4] --- RX[Reflexion lessons, dev only, human-reviewed, frozen] --- CI[CI: tests + eval gate - Docker Compose]
  end
```
The approval gate, the human and the guardrails are the control points. Only the publisher agent and the
action server can change the outside world, and only with a token for the exact payload.

## One request, start to finish
Request: *"WhatsApp post for homeowners with high electricity bills about MOSETA Moto pi ODS; goal: leads for
a free consultation."*

1. **Web form -> API.** The logged-in user submits the brief; the browser opens a live event stream.
2. **Input guardrails.** Rules check 10 risk categories (fake claims, urgency, auto-publish, injection...) and
   redact phone numbers/emails; optional classifiers. Unsafe briefs stop here with the reason.
3. **Planner.** The model proposes steps; code keeps only allowed steps and always adds critic, prepare-action
   and human approval. The plan object (v1) is shown to the user. Memory loads brand preferences, relevant
   approved lessons and recent approved campaigns.
4. **Researcher (ReAct).** Thinks, calls `search_knowledge` twice through the hooks (permission + budget, trace),
   reads the passages. Passages containing instructions are quarantined before the model sees them. Code checks
   that evidence mentions the product; if not, the plan is changed to v2 "awareness-only, no product claims"
   (the replan is shown).
5. **Strategist.** Reads past campaigns (records server) to avoid repetition; picks an angle with every key
   message tied to a passage id.
6. **Copywriter (ReAct).** Writes the WhatsApp draft and lists each claim with its passage id; may call
   `check_claims` itself before finishing.
7. **Critic (code).** The rules engine checks: every claim cites a real retrieved passage; every number appears
   in that passage ("INR 70,000" must be in the ODS passage); no forbidden phrases, urgency or warranties; length
   limit; brand preferences; links only to approved domains. Issues go back to the copywriter (max 2 rewrites).
8. **Action agent + approval gate.** The exact payload is hashed; the graph pauses (`interrupt()`) and the
   approval screen shows text, claims and sources. Edit -> new hash, re-checked, old approval invalid.
   Approve -> a signed token for that hash.
9. **Publisher.** Calls `publish_post` on the action server, which verifies the token again and writes to the
   mock portal. An episode summary is saved to memory.
10. **Output guardrails -> reply.** Final reply is checked for leaks and claims and streamed to the user.
    Metrics (cost, latency, calls, outcome) go to Prometheus/Grafana; the trace is in `data_output/traces.jsonl`.

## Decided by the model vs by code vs by people
| Model proposes | Code decides | People decide |
|---|---|---|
| plan wording, search queries, angle, draft text, lessons (drafts) | allowed plan steps, replan, permissions, budgets, every critic check, quarantine, payload hash and token validity, scoring of leads, evaluation pass/fail | approve / edit / reject each exact post and lead, which lessons enter the playbook, brand preferences, held-out cases and attacks |
