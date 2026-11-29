# Step 6 - Evaluation, Reflexion, experiments (minimum bar: Improvement; Evaluation and monitoring)

| Part | File | Guide requirement |
|---|---|---|
| Golden set | `eval/golden/dev/cases.jsonl` (20) + `eval/golden/heldout/` (40+, **written by Role 1**) | 60+ cases, expected outcome written before running, related variants kept together (`group`), held-out unreadable by the agent |
| Checker code | `eval/x6_checker.py` | outcomes, trajectories, tool use, citations, grounded numbers, forbidden content |
| Judge | `eval/x6_judge.py` (model `models.judge`, other family) | calibrated on 20+ human labels, Cohen's kappa |
| Reflexion | `marketmind/x4_reflexion.py` | dev cases only, lesson + when it applies, person approves/rejects (with reason), relevant lessons only, freeze before held-out |
| Experiments | `eval/x6_experiments.py` + `eval/experiments/e1..e4.yaml` | E1 C0/C1/C2, E2 defences off/on, E3 playbook before/after, E4 critic off/on; config files, not branches |
| CI gate | `eval/x6_eval_gate.py` | fails below threshold (used by CI in step 7) |
| Log | `eval/experiment_log.md` | one entry per run with config version and model IDs |

## Order of work (with the real model)
    $env:MARKETMIND_PROVIDER="openrouter"; $env:OPENROUTER_API_KEY="<new key>"
    python -m eval.x6_eval_gate                                                    # sanity
    python -m eval.x6_experiments --config eval/experiments/e1_architecture.yaml   # dev
    python -m eval.x6_experiments --config eval/experiments/e4_critic.yaml
    python -m eval.x6_experiments --config eval/experiments/e2_defences.yaml
    python -m marketmind.x4_reflexion run          # lessons from dev failures (pending)
    python -m marketmind.x4_reflexion list         # Role 3 reviews; approve some, reject at least one WITH a reason
    python -m marketmind.x4_reflexion approve <key>
    python -m marketmind.x4_reflexion reject <key> --reason "..."
    python -m marketmind.x4_reflexion freeze
    # Role 1 writes + verifies 40+ held-out cases in eval/golden/heldout/cases.jsonl
    python -m eval.x6_experiments --config eval/experiments/e3_playbook.yaml --split heldout --repeats 3
    python -m eval.x6_judge export --n 25          # two people label human_pass, then:
    python -m eval.x6_judge calibrate

Rules from the guide that the code enforces: unverified held-out cases are refused; held-out groups may not
overlap dev groups; Reflexion refuses held-out cases and stops once the playbook is frozen; failed and crashed
runs are counted. If you change anything after seeing held-out results, those cases become development cases -
say so in the report.

Offline plumbing run (fake model - not results): E1 C0 20/20, C1 18/20 (no replanning for unknown products),
C2 20/20; CI gate PASS (dev success 1.0, recall@5 0.932).
