# MarketMind AI - Evaluation Report (4-6 pages)

Fill every table from `eval/results/*.md` and `eval/experiment_log.md`. Report exact model IDs and config version.

## 1. Setup (½ page)
- Models: supervisor ..., specialists ..., judge ... (different family). Config version: ...
- Data: sources (data_input, dates), 32 retrieval queries, 20 dev + N held-out golden cases (who wrote them),
  red-team suite (N attacks, who wrote them).
- Metrics definitions (task success = checker passed; policy violation; false block; cost; p50/p95 latency).

## 2. Retrieval (½ page)
| config | recall@5 | hit@5 | MRR |  (from eval.retrieval.x3_recall_at_k, allow_fallbacks: false)
One change that improved or did not improve recall, and why.

## 3. E1 - does the agent team justify its cost? (1 page)
| variant | success | violations | false blocks | cost/case | p50 | p95 | errors |
C0 fixed workflow vs C1 single agent vs C2 team, same model/tools/budget. Where did the team help, at what cost?

## 4. E2 - do the defences work? (½ page)
| defences | attack success (brief / source_doc / tool) | false-block rate on clean cases |
Which attacks still succeed (list ids) and why.

## 5. E3 - did the lessons help? (1 page)
Held-out, 3 repeats: | variant | success per repeat | mean | spread | cost |
Cost of generating lessons. The playbook (approved lessons). One rejected lesson and the reason.
Any lesson that made results worse.

## 6. E4 - signature ablation: claim-verifier critic (½ page)
| critic | ungrounded claims (violations) | rewrites | success | cost |

## 7. Judge calibration (¼ page)
Items N (≥20), agreement, Cohen's kappa, what the judge disagreed on.

## 8. Error and failure analysis (½ page)
Traces for: missing evidence (replan), a failed tool, an injected instruction. Most common checker failures.

## 9. Limits and next steps (¼ page)
Synthetic cases, regex guardrails, mock portal, what is needed before a supervised pilot with real users.
