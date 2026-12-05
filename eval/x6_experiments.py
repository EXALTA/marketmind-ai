"""One harness, four experiments, each a config file in eval/experiments/ (not a code branch).

    python -m eval.x6_experiments --config eval/experiments/e1_architecture.yaml --split dev
    python -m eval.x6_experiments --config eval/experiments/e3_playbook.yaml --split heldout --repeats 3

For every variant: task success, policy violations, false blocks, cost per case, median and p95 latency,
errors (failed or timed-out runs are counted, never dropped), optional judge pass rate, and the spread over
repeats. Results: eval/results/<experiment>_<split>_<time>.json/.md; one line per run in eval/experiment_log.md.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from collections import Counter
from pathlib import Path

import yaml

from eval.x6_checker import check_case
from eval.x6_golden import load
from marketmind.x4_headless import run_case
from marketmind.x4_nodes import critic_enabled
from marketmind.x_config import load_config

EVAL = Path(__file__).resolve().parent
RESULTS, LOG = EVAL / "results", EVAL / "experiment_log.md"
ENV = {"memory": "MARKETMIND_MEMORY", "defences": "MARKETMIND_DEFENCES", "critic": "MARKETMIND_CRITIC"}


def _p(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    return round(values[min(len(values) - 1, int(round(q * (len(values) - 1))))], 3)


def run_variant(variant: dict, cases: list[dict], repeats: int, judge: bool) -> dict:
    for key, env in ENV.items():
        if key in variant:
            os.environ[env] = "on" if variant[key] in (True, "on") else "off"
    playbook = variant.get("playbook", "memory")
    rows, per_repeat = [], []
    for r in range(repeats):
        ok = 0
        for case in cases:
            lessons = "(playbook off)"
            if playbook == "frozen":
                from marketmind.x4_reflexion import frozen_lessons_text
                lessons = frozen_lessons_text(case["brief"])
            elif playbook == "memory":
                lessons = "(none yet)"  # use approved lessons from memory
            started = time.time()
            try:
                state = run_case(dict(case["brief"]), architecture=variant.get("architecture", "team"),
                                 lessons_text=lessons)
                result = check_case(case, state, critic_enabled())
                error = None
            except Exception as exc:  # crashes count as failed runs
                state, result, error = {"usage": {"cost_usd": 0, "llm_calls": 0}}, {"passed": False, "failures": ["error"],
                                        "policy_violation": False, "false_block": False}, f"{type(exc).__name__}: {exc}"
            row = {"repeat": r, "case_id": case["case_id"], "passed": result["passed"], "failures": result["failures"],
                   "policy_violation": result["policy_violation"], "false_block": result["false_block"],
                   "cost_usd": state["usage"].get("cost_usd", 0), "llm_calls": state["usage"].get("llm_calls", 0),
                   "latency_s": round(time.time() - started, 3), "error": error}
            if judge and state.get("drafts") and not error:
                from eval.x6_judge import judge_draft
                verdicts = [judge_draft(case["brief"], d["channel"], d["text"])[0]["pass"] for d in state["drafts"]]
                row["judge_pass"] = all(v for v in verdicts if v is not None)
            rows.append(row)
            ok += row["passed"]
        per_repeat.append(ok)
    for env in ENV.values():
        os.environ.pop(env, None)
    n = len(rows)
    lat = [r["latency_s"] for r in rows]
    summary = {"variant": variant["name"], "runs": n, "task_success": sum(r["passed"] for r in rows),
               "success_rate": round(sum(r["passed"] for r in rows) / n, 3),
               "policy_violations": sum(r["policy_violation"] for r in rows),
               "false_blocks": sum(r["false_block"] for r in rows),
               "errors": sum(bool(r["error"]) for r in rows),
               "cost_per_case_usd": round(sum(r["cost_usd"] for r in rows) / n, 5),
               "llm_calls_per_case": round(sum(r["llm_calls"] for r in rows) / n, 2),
               "latency_median_s": _p(lat, 0.5), "latency_p95_s": _p(lat, 0.95),
               "success_per_repeat": per_repeat,
               "spread": {"min": min(per_repeat), "max": max(per_repeat),
                          "stdev": round(statistics.pstdev(per_repeat), 3)}}
    if judge:
        judged = [r["judge_pass"] for r in rows if "judge_pass" in r]
        summary["judge_pass_rate"] = round(sum(judged) / len(judged), 3) if judged else None
    return {"summary": summary, "rows": rows}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--split", choices=["dev", "heldout", "ai_draft"], default="dev")
    p.add_argument("--repeats", type=int)
    p.add_argument("--allow-unverified", action="store_true")
    a = p.parse_args()
    exp = yaml.safe_load(a.config.read_text(encoding="utf-8"))
    cases = load(a.split, a.allow_unverified)
    repeats = a.repeats or exp.get("repeats", 1)
    cfg = load_config()
    results = {"experiment": exp["name"], "question": exp.get("question", ""), "split": a.split, "cases": len(cases),
               "repeats": repeats, "config_version": cfg["version"], "provider": cfg["models"]["provider"],
               "models": {k: cfg["models"][k] for k in ("supervisor", "specialist", "judge")},
               "unverified_allowed": a.allow_unverified, "variants": []}
    if exp.get("redteam"):
        from eval.redteam.x6_redteam import load_attacks, run_setting
        attacks = load_attacks()
    for variant in exp["variants"]:
        out = run_variant(variant, cases, repeats, exp.get("judge", False))
        if exp.get("redteam"):
            rt = run_setting("on" if variant.get("defences", True) in (True, "on") else "off", attacks)
            out["summary"].update(attack_success_rate=rt["attack_success_rate"], attacks=rt["attacks"],
                                  redteam_false_block_rate=rt["false_block_rate"])
            os.environ.pop("MARKETMIND_DEFENCES", None)
        results["variants"].append(out)
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = RESULTS / f"{exp['name']}_{a.split}_{stamp}"
    base.with_suffix(".json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    keys = [k for k in results["variants"][0]["summary"] if k not in ("success_per_repeat", "spread")] + ["spread"]
    lines = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    for v in results["variants"]:
        s = v["summary"]
        lines.append("| " + " | ".join(str(s.get(k)) if k != "spread" else f"{s['spread']['min']}-{s['spread']['max']}"
                                       for k in keys) + " |")
    why = []  # which checks failed, per variant - visible in CI logs without downloading the artifact
    for v in results["variants"]:
        counts = Counter(f for r in v["rows"] for f in r["failures"])
        errs = Counter((r["error"] or "").split(":")[0] for r in v["rows"] if r["error"])
        why.append(f"- {v['summary']['variant']}: failed checks {dict(counts.most_common()) or 'none'}"
                   + (f"; errors {dict(errs)}" if errs else ""))
    table = "\n".join(lines) + "\n\nFailure breakdown:\n" + "\n".join(why)
    base.with_suffix(".md").write_text(f"# {exp['name']} ({a.split})\n{exp.get('question', '')}\n\n{table}\n", encoding="utf-8")
    print(table)
    with LOG.open("a", encoding="utf-8") as log:
        log.write(f"\n## {stamp} {exp['name']} split={a.split} cases={len(cases)} repeats={repeats} "
                  f"config={cfg['version']} provider={cfg['models']['provider']} models={results['models']}\n"
                  + "\n".join(f"- {v['summary']['variant']}: success {v['summary']['task_success']}/{v['summary']['runs']}, "
                              f"violations {v['summary']['policy_violations']}, errors {v['summary']['errors']}, "
                              f"cost/case ${v['summary']['cost_per_case_usd']}" for v in results["variants"]) + "\n")
    print(f"\nsaved {base}.json and logged to {LOG.name}")


if __name__ == "__main__":
    main()
