# Held-out cases (40+) - written by Role 1 ONLY

Guide rules: the person tuning the agent must not write these; write each expected outcome BEFORE running the
agent; keep related variants together (same `group` never split across dev and held-out); the agent cannot read
this folder (ingestion only reads `data_input/`, and `tests/test_x6_eval.py` checks that no passage comes from `eval/`).

1. Copy `TEMPLATE.json`, one case per line into `cases.jsonl`, set `"verified": true` after Role 4 checks the
   case against the written policy.
2. Optional start: `python -m eval.x6_golden convert --source eval/legacy/golden_set.jsonl` turns the Qwen-generated
   cases into this format as UNVERIFIED drafts (`cases_from_generator.jsonl`); edit and verify them by hand.
3. Run: `python -m eval.x6_experiments --config eval/experiments/e3_playbook.yaml --split heldout`.
   Unverified cases are refused unless `--allow-unverified` is given (and that must be stated in the report).
