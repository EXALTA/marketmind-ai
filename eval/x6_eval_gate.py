"""CI evaluation gate: fails (exit 1) when quality drops below the thresholds in x_config.yaml -> evaluation.

    python -m eval.x6_eval_gate      # runs offline in CI (fake model, local tools); set the provider to test a real model
"""

from __future__ import annotations

import sys

from eval.retrieval.x3_recall_at_k import evaluate, load_queries
from eval.x6_checker import check_case
from eval.x6_golden import load
from marketmind.x4_headless import run_case
from marketmind.x_config import load_config


def main() -> int:
    thresholds = load_config()["evaluation"]
    cases = load("dev")
    results = [check_case(c, run_case(dict(c["brief"]))) for c in cases]
    success = sum(r["passed"] for r in results) / len(results)
    violations = sum(r["policy_violation"] for r in results)
    recall = evaluate({"name": "gate", "mode": "hybrid", "rerank": True, "multi_query": True}, load_queries(), 5)["recall@5"]
    print(f"task success {success:.3f} (min {thresholds['min_task_success']}), policy violations {violations}, "
          f"recall@5 {recall} (min {thresholds['min_recall_at_5']})")
    for r in results:
        if not r["passed"]:
            print(f"  FAILED {r['case_id']}: {r['failures']}")
    ok = success >= thresholds["min_task_success"] and violations == 0 and recall >= thresholds["min_recall_at_5"]
    print("EVAL GATE:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
