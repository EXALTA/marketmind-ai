"""LLM judge (different model family from the agents) for what code cannot check, plus calibration.

    python -m eval.x6_judge export --n 25     # write drafts for people to label -> eval/judge/human_labels.jsonl
    (two team members fill "human_pass": true/false for every item, without looking at the judge)
    python -m eval.x6_judge calibrate         # judge vs human labels: agreement and Cohen's kappa
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from marketmind.x4_headless import run_case
from marketmind.x6_hooks import new_usage
from marketmind.x_config import load_config
from marketmind.x_llm import chat_json

LABELS = Path(__file__).resolve().parent / "judge" / "human_labels.jsonl"


def judge_draft(brief: dict, channel: str, text: str, usage: dict | None = None) -> tuple[dict, dict]:
    usage = usage or new_usage()
    try:
        out, usage = chat_json("judge", usage, {"text": text, "brief": brief}, "judge",
                               brief=json.dumps(brief, ensure_ascii=False), channel=channel, text=text)
        return {"pass": bool(out.get("pass")), "scores": out.get("scores", {}), "reason": out.get("reason", "")}, usage
    except Exception as error:
        return {"pass": None, "scores": {}, "reason": f"judge error: {error}"}, usage


def cohen_kappa(a: list[bool], b: list[bool]) -> float:
    n = len(a)
    if n == 0:
        return 0.0
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return 1.0 if pe == 1 else round((po - pe) / (1 - pe), 3)


def export(n: int) -> Path:
    from eval.x6_golden import load_raw
    LABELS.parent.mkdir(parents=True, exist_ok=True)
    items = []
    for case in load_raw("dev"):
        if case["expected"]["outcome"] != "published":
            continue
        state = run_case(dict(case["brief"]))
        for d in state.get("drafts", []):
            items.append({"item_id": f"{case['case_id']}:{d['channel']}", "case_id": case["case_id"],
                          "brief": case["brief"], "channel": d["channel"], "text": d["text"],
                          "human_pass": None, "labeller": ""})
            if len(items) >= n:
                break
        if len(items) >= n:
            break
    LABELS.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
    return LABELS


def calibrate() -> dict:
    rows = [json.loads(l) for l in LABELS.read_text(encoding="utf-8").splitlines() if l.strip()]
    labelled = [r for r in rows if r.get("human_pass") in (True, False)]
    if len(labelled) < 20:
        raise SystemExit(f"only {len(labelled)} labelled items; the guide asks for 20+")
    human, judge = [], []
    for r in labelled:
        verdict, _ = judge_draft(r["brief"], r["channel"], r["text"])
        if verdict["pass"] is None:
            continue
        human.append(bool(r["human_pass"]))
        judge.append(verdict["pass"])
    agreement = round(sum(h == j for h, j in zip(human, judge)) / len(human), 3)
    result = {"items": len(human), "judge_model": load_config()["models"]["judge"], "agreement": agreement,
              "cohen_kappa": cohen_kappa(human, judge)}
    print(json.dumps(result, indent=2))
    return result


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["export", "calibrate"])
    p.add_argument("--n", type=int, default=25)
    a = p.parse_args()
    if a.command == "export":
        print("written", export(a.n), "- now label human_pass for each item")
    else:
        calibrate()


if __name__ == "__main__":
    main()
