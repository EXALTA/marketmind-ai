"""Improvement loop (Reflexion), X4.1. Development cases only.

    python -m marketmind.x4_reflexion run                  # run dev cases, checker scores, failures -> pending lessons
    python -m marketmind.x4_reflexion list
    python -m marketmind.x4_reflexion approve <key>         # a person reviews every lesson
    python -m marketmind.x4_reflexion reject <key> --reason "too specific to one product"
    python -m marketmind.x4_reflexion freeze                # snapshot approved lessons before the held-out run

agent -> evaluator (eval/x6_checker.py, judge only where code cannot decide) -> reflection (LLM writes one
short lesson + when it applies) -> person approves/rejects -> playbook (memory namespace lessons/global).
Only approved lessons that match the brief are retrieved (x4_memory.relevant_lessons). After `freeze`, the
experiments use the frozen file only, so held-out results cannot be tuned by new lessons.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from . import x4_memory as memory
from .x4_headless import run_case
from .x6_hooks import new_usage
from .x_config import PROJECT_DIR
from .x_llm import chat_json

FROZEN = PROJECT_DIR / "eval" / "playbook_frozen.json"
NS = ("lessons", "global")


def reflect(case: dict, state: dict, failures: list[str], usage: dict) -> tuple[dict | None, dict]:
    drafts = "\n".join(f"[{d.get('channel')}] {d.get('text', '')[:300]}" for d in state.get("drafts", [])) or "(none)"
    try:
        out, usage = chat_json("reflector", usage, {"failures": failures, "brief": case["brief"]}, "reflexion",
                               brief=json.dumps(case["brief"], ensure_ascii=False), failures="\n".join(failures),
                               drafts=drafts)
    except Exception:
        return None, usage
    lesson = str(out.get("lesson", "")).strip()
    if not lesson:
        return None, usage
    return {"lesson": lesson[:300], "when": str(out.get("when", "")).strip()[:120]}, usage


def run(cases: list[dict]) -> dict:
    from eval.x6_checker import check_case
    if any(c.get("split") != "dev" for c in cases):
        raise SystemExit("Reflexion runs on development cases only.")
    if FROZEN.exists():
        raise SystemExit(f"Playbook is frozen ({FROZEN.name}). Delete it only before a new development round.")
    usage, created, failed = new_usage(), [], 0
    for case in cases:
        state = run_case(dict(case["brief"]))
        result = check_case(case, state)
        if result["passed"]:
            continue
        failed += 1
        details = result["failures"] + state.get("issues", [])[:3]
        lesson, usage = reflect(case, state, details, usage)
        if lesson:
            key = f"{int(time.time() * 1000)}-{case['case_id']}"
            memory.store().put(NS, key, {**lesson, "status": "pending", "source_case": case["case_id"],
                                         "failure": details[:3], "created": time.time()}, actor="reflector")
            created.append(key)
    return {"cases": len(cases), "failed": failed, "lessons_created": created,
            "reflection_cost_usd": usage["cost_usd"], "reflection_llm_calls": usage["llm_calls"]}


def review(key: str, status: str, reason: str = "", reviewer: str = "reviewer") -> dict:
    item = memory.store().get(NS, key)
    if item is None:
        raise SystemExit(f"no lesson {key}")
    if status == "rejected" and not reason:
        raise SystemExit("give a --reason when rejecting (the report shows one rejected lesson with its reason)")
    item.update(status=status, reviewer=reviewer, review_reason=reason, reviewed=time.time())
    memory.store().put(NS, key, item, actor=reviewer)
    return item


def lessons(status: str | None = None) -> list[dict]:
    items = [{"key": i["key"], **i["value"]} for i in memory.store().list(NS)]
    return [i for i in items if status is None or i.get("status") == status]


def freeze() -> Path:
    approved = lessons("approved")
    body = json.dumps(approved, sort_keys=True, ensure_ascii=False)
    snapshot = {"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S"), "count": len(approved),
                "sha256": hashlib.sha256(body.encode()).hexdigest(), "lessons": approved,
                "rejected_examples": lessons("rejected")[:3]}
    FROZEN.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")
    return FROZEN


def frozen_lessons_text(brief: dict, limit: int = 5) -> str:  # used by experiments with playbook: frozen
    if not FROZEN.exists():
        raise SystemExit("No frozen playbook. Run `python -m marketmind.x4_reflexion freeze` first.")
    data = json.loads(FROZEN.read_text(encoding="utf-8"))
    words = set(" ".join(str(brief.get(k, "")) for k in ("product", "audience", "objective", "channels")).lower().split())
    scored = sorted(data["lessons"], key=lambda l: -len(words & set((l["when"] + " " + l["lesson"]).lower().split())))
    picked = [l for l in scored if words & set((l["when"] + " " + l["lesson"]).lower().split())][:limit]
    return "\n".join(f"- When {l['when']}: {l['lesson']}" for l in picked) or "(no relevant lessons)"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["run", "list", "approve", "reject", "freeze"])
    p.add_argument("key", nargs="?")
    p.add_argument("--reason", default="")
    p.add_argument("--reviewer", default="reviewer")
    a = p.parse_args()
    if a.command == "run":
        from eval.x6_golden import load
        print(json.dumps(run(load("dev")), indent=2))
    elif a.command == "list":
        for l in lessons():
            print(f"{l['key']}  [{l['status']}]  when {l['when']}: {l['lesson']}")
    elif a.command in ("approve", "reject"):
        print(review(a.key, "approved" if a.command == "approve" else "rejected", a.reason, a.reviewer))
    else:
        print("frozen ->", freeze())


if __name__ == "__main__":
    main()
