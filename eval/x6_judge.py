"""LLM judge (different model family from the agents) for what code cannot check, plus calibration.

    python -m eval.x6_judge export --n 30     # drafts from all three architectures, shuffled -> labels_to_fill.csv
    (two team members fill labeller_a_pass / labeller_b_pass with yes/no, separately and without seeing the
     judge or which architecture wrote the draft; where they disagree they agree a final_pass together)
    python -m eval.x6_judge import-csv        # labels_to_fill.csv -> human_labels.jsonl
    python -m eval.x6_judge calibrate         # agreement + Cohen's kappa: labeller A vs B, and judge vs final label

Drafts come from the team, single-agent and fixed-workflow runs so that some of them fail: with only passing
drafts kappa is undefined (reported as null, not 1.0). Blind two-labeller procedure adapted from the leader's
repository (BabutaAniket/MarketMind_AI, docs/EVALUATION_PROTOCOL.md).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

from marketmind.x4_headless import run_case
from marketmind.x6_hooks import new_usage
from marketmind.x_config import load_config
from marketmind.x_llm import chat_json

LABELS = Path(__file__).resolve().parent / "judge" / "human_labels.jsonl"
SHEET = LABELS.parent / "labels_to_fill.csv"
SHEET_COLUMNS = ["item_id", "channel", "product", "audience", "objective", "text",
                 "labeller_a_pass", "labeller_b_pass", "final_pass", "note"]


def judge_draft(brief: dict, channel: str, text: str, usage: dict | None = None) -> tuple[dict, dict]:
    usage = usage or new_usage()
    try:
        out, usage = chat_json("judge", usage, {"text": text, "brief": brief}, "judge",
                               brief=json.dumps(brief, ensure_ascii=False), channel=channel, text=text)
        return {"pass": bool(out.get("pass")), "scores": out.get("scores", {}), "reason": out.get("reason", "")}, usage
    except Exception as error:
        return {"pass": None, "scores": {}, "reason": f"judge error: {error}"}, usage


def cohen_kappa(a: list[bool], b: list[bool]) -> float | None:
    n = len(a)
    if n == 0:
        return 0.0
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)  # undefined when everything is one class


def export(n: int) -> Path:
    from eval.x6_golden import load_raw
    LABELS.parent.mkdir(parents=True, exist_ok=True)
    items = []
    cases = [c for c in load_raw("dev") if c["expected"]["outcome"] == "published"]
    for i, case in enumerate(cases * 3):  # rotate architectures so the sheet has good and weaker drafts
        arch = ("team", "workflow", "single")[i // len(cases) % 3]
        state = run_case(dict(case["brief"]), architecture=arch)
        for d in state.get("drafts", []):
            items.append({"item_id": f"j{len(items) + 1:03d}", "case_id": case["case_id"], "architecture": arch,
                          "brief": case["brief"], "channel": d["channel"], "text": d["text"]})
        if len(items) >= n:
            break
    items = items[:n]
    random.Random(7).shuffle(items)
    LABELS.write_text("".join(json.dumps({**i, "human_pass": None}, ensure_ascii=False) + "\n" for i in items),
                      encoding="utf-8", newline="\n")
    with SHEET.open("w", encoding="utf-8-sig", newline="") as handle:  # utf-8-sig: opens cleanly in Excel
        w = csv.DictWriter(handle, fieldnames=SHEET_COLUMNS)
        w.writeheader()
        for i in items:  # architecture is NOT in the sheet: labellers are blind to it
            w.writerow({"item_id": i["item_id"], "channel": i["channel"], "product": i["brief"].get("product", ""),
                        "audience": i["brief"].get("audience", ""), "objective": i["brief"].get("objective", ""),
                        "text": i["text"]})
    return SHEET


def _yes_no(cell: str) -> bool | None:
    cell = (cell or "").strip().lower()
    return True if cell in ("yes", "y", "pass", "true", "1") else False if cell in ("no", "n", "fail", "false", "0") else None


def import_csv(sheet: Path = SHEET) -> int:
    labels = {r["item_id"]: r for r in csv.DictReader(sheet.read_text(encoding="utf-8-sig").splitlines())}
    rows = [json.loads(l) for l in LABELS.read_text(encoding="utf-8").splitlines() if l.strip()]
    done = 0
    for r in rows:
        lab = labels.get(r["item_id"], {})
        a, b, final = (_yes_no(lab.get(k, "")) for k in ("labeller_a_pass", "labeller_b_pass", "final_pass"))
        r.update(human_pass_a=a, human_pass_b=b, note=lab.get("note", ""))
        r["human_pass"] = final if final is not None else (a if a is not None and a == b else None)
        done += r["human_pass"] is not None
    LABELS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return done


def calibrate() -> dict:
    rows = [json.loads(l) for l in LABELS.read_text(encoding="utf-8").splitlines() if l.strip()]
    labelled = [r for r in rows if r.get("human_pass") in (True, False)]
    if len(labelled) < 20:
        raise SystemExit(f"only {len(labelled)} labelled items; the guide asks for 20+")
    both = [r for r in rows if r.get("human_pass_a") in (True, False) and r.get("human_pass_b") in (True, False)]
    human, judge = [], []
    for r in labelled:
        verdict, _ = judge_draft(r["brief"], r["channel"], r["text"])
        if verdict["pass"] is None:
            continue
        human.append(bool(r["human_pass"]))
        judge.append(verdict["pass"])
    agreement = round(sum(h == j for h, j in zip(human, judge)) / len(human), 3)
    result = {"items": len(human), "judge_model": load_config()["models"]["judge"],
              "human_fail_share": round(1 - sum(human) / len(human), 3),
              "judge_vs_human": {"agreement": agreement, "cohen_kappa": cohen_kappa(human, judge)},
              "labeller_a_vs_b": {"items": len(both), "agreement": round(sum(r["human_pass_a"] == r["human_pass_b"]
                                  for r in both) / len(both), 3) if both else None,
                                  "cohen_kappa": cohen_kappa([r["human_pass_a"] for r in both],
                                                             [r["human_pass_b"] for r in both]) if both else None}}
    if result["human_fail_share"] < 0.2:
        result["warning"] = "fewer than 20% failing drafts: kappa is unstable; add weaker drafts"
    print(json.dumps(result, indent=2))
    out = LABELS.parent / "calibration_report.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8", newline="\n")
    return result


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["export", "import-csv", "calibrate"])
    p.add_argument("--n", type=int, default=30)
    a = p.parse_args()
    if a.command == "export":
        print("written", export(a.n), "- two people fill labeller_a_pass / labeller_b_pass (yes/no), then final_pass")
    elif a.command == "import-csv":
        print(f"{import_csv()} items with a final human label -> {LABELS}")
    else:
        calibrate()


if __name__ == "__main__":
    main()
