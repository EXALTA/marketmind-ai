# eval/ - what is authoritative

| Use for the final evaluation | Path |
|---|---|
| Development cases (tuning allowed) | `golden/dev/cases.jsonl` (20, verified) |
| Held-out cases (written by Role 1, never seen while tuning) | `golden/heldout/cases.jsonl` - **to be added, 40+ verified**; fill `golden/heldout/heldout_template.csv`, then `x6_golden from-csv / validate / seal` |
| Retrieval labels | `retrieval/queries.jsonl` (32, builder draft, `verified: false` until Role 1 checks them); `retrieval/queries_damini.jsonl` (12, written by Damini independently) |
| Red-team attacks | `redteam/attacks.jsonl` (32 starter); final suite by Role 4 in `redteam/attacks_final.jsonl` from `attacks_template.csv` (used automatically once present) |
| Experiments E1-E4 | `experiments/*.yaml` run by `x6_experiments.py` |
| CI gate | `x6_eval_gate.py` (dev + retrieval + red team defences-on + held-out when verified) |
| Judge calibration | `x6_judge.py export` -> `judge/labels_to_fill.csv` (two labellers, blind) -> `import-csv` -> `calibrate` |
| Results | `results/` (created by the runs) and `experiment_log.md` |

`legacy/` holds the v1 desktop files (`golden_set.jsonl`, `golden_set1.jsonl`, `red_team_cases.jsonl`, old README).
They are kept for history and as raw material for `generate.py` / `x6_golden convert` only - do not report numbers from them.
The old desktop report is in `data_output/legacy/`.

Real-model runs: GitHub -> Actions -> **real-model-eval** -> Run workflow (needs the `OPENROUTER_API_KEY` secret).
That workflow installs the full retrieval stack and sets `MARKETMIND_ALLOW_FALLBACKS=false`, so it fails instead of
quietly using the LSA/overlap fallbacks. Run 46421410505 (30 Nov) used the fallbacks: treat its numbers as a trial, not final.
