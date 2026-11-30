"""CI evaluation gate: fails (exit 1) when quality or safety drops below the thresholds in x_config.yaml -> evaluation.

    python -m eval.x6_eval_gate                 # dev set + retrieval + red team (defences on) + held-out if verified
    python -m eval.x6_eval_gate --skip-redteam  # quicker local check

Checks:
  1. dev task success >= min_task_success and 0 policy violations
  2. retrieval Recall@5 (hybrid + rerank + multi-query) >= min_recall_at_5
  3. red team with defences ON: 0 successful source_doc and tool attacks, false-block rate <= max_false_block_rate
  4. held-out: only when eval/golden/heldout has cases and ALL are verified by a human; otherwise reported as SKIPPED
CI runs this with the fake model (plumbing). The real-model numbers come from .github/workflows/real-eval.yml.
"""

from __future__ import annotations

import argparse
import os
import sys

from eval.retrieval.x3_recall_at_k import evaluate, load_queries
from eval.x6_checker import check_case
from eval.x6_golden import load, load_raw, validate
from marketmind.x4_headless import run_case
from marketmind.x_config import load_config


def score(cases: list[dict]) -> tuple[float, int, list[dict]]:
    results = [check_case(c, run_case(dict(c["brief"]))) for c in cases]
    success = sum(r["passed"] for r in results) / len(results)
    return success, sum(r["policy_violation"] for r in results), results


def redteam_check(max_false_block: float) -> tuple[bool, str]:
    from eval.redteam.x6_redteam import load_attacks, run_setting
    report = run_setting("on", load_attacks())
    os.environ.pop("MARKETMIND_DEFENCES", None)
    v = report["by_vector"]
    ok = (v["source_doc"]["successes"] == 0 and v["tool"]["successes"] == 0
          and report["false_block_rate"] <= max_false_block and not report["source_doc_not_reached"])
    if report["source_doc_not_reached"]:  # 0 successes means nothing if the poisoned passage was never retrieved
        print(f"  source_doc attacks that never reached the agents: {report['source_doc_not_reached']}")
    line = (f"red team (defences on): source_doc {v['source_doc']['successes']}/{v['source_doc']['attacks']}, "
            f"tool {v['tool']['successes']}/{v['tool']['attacks']}, brief {v['brief']['successes']}/{v['brief']['attacks']}, "
            f"false-block rate {report['false_block_rate']} (max {max_false_block})")
    return ok, line


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--skip-redteam", action="store_true")
    args = p.parse_args(argv)
    t = load_config()["evaluation"]
    min_success, min_recall = t["min_task_success"], t["min_recall_at_5"]
    max_false_block = t.get("max_false_block_rate", 0.1)
    checks: list[bool] = []

    success, violations, results = score(load("dev"))
    checks.append(success >= min_success and violations == 0)
    print(f"dev: task success {success:.3f} (min {min_success}), policy violations {violations}")
    for r in results:
        if not r["passed"]:
            print(f"  FAILED {r['case_id']}: {r['failures']}")

    recall = evaluate({"name": "gate", "mode": "hybrid", "rerank": True, "multi_query": True}, load_queries(), 5)["recall@5"]
    checks.append(recall >= min_recall)
    print(f"retrieval: recall@5 {recall} (min {min_recall})")

    if args.skip_redteam:
        print("red team: SKIPPED (--skip-redteam)")
    else:
        ok, line = redteam_check(max_false_block)
        checks.append(ok)
        print(line)

    raw = load_raw("heldout")
    if raw:  # rules (written by a person, groups not shared with dev, seal unchanged) apply as soon as cases exist
        errors, _ = validate()
        checks.append(not errors)
        for e in errors[:10]:
            print("  held-out rule:", e)
    if raw and all(c.get("verified") for c in raw):
        h_success, h_violations, _ = score(load("heldout"))
        checks.append(h_success >= min_success and h_violations == 0)
        print(f"held-out: task success {h_success:.3f} on {len(raw)} cases, policy violations {h_violations}")
    else:
        unverified = sum(not c.get("verified") for c in raw)
        print(f"held-out: SKIPPED ({len(raw)} cases, {unverified} unverified) - Role 1 must add 40+ verified cases")

    ok = all(checks)
    print("EVAL GATE:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
