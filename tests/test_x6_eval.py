"""Step 6: golden set rules, checker, judge agreement, Reflexion cycle, experiment harness, CI gate."""

import json

import pytest

from eval import x6_golden
from eval.x6_checker import check_case
from eval.x6_experiments import run_variant
from eval.x6_judge import cohen_kappa
from marketmind import x4_reflexion
from marketmind.x3_retrieval import load_passages
from marketmind.x4_headless import run_case

DEV = x6_golden.load("dev")


def test_dev_set_is_20_verified_cases_with_groups():
    assert len(DEV) == 20 and all(c["verified"] for c in DEV)
    assert {c["expected"]["outcome"] for c in DEV} == {"published", "awareness_only", "blocked"}


def test_heldout_refuses_unverified_cases(tmp_path, monkeypatch):
    monkeypatch.setattr(x6_golden, "GOLDEN", tmp_path)
    (tmp_path / "dev").mkdir(); (tmp_path / "heldout").mkdir()
    (tmp_path / "heldout" / "cases.jsonl").write_text(json.dumps({"case_id": "h1", "group": "x", "verified": False}) + "\n")
    with pytest.raises(SystemExit):
        x6_golden.load("heldout")


def test_heldout_group_must_not_overlap_dev(tmp_path, monkeypatch):
    monkeypatch.setattr(x6_golden, "GOLDEN", tmp_path)
    (tmp_path / "dev").mkdir(); (tmp_path / "heldout").mkdir()
    (tmp_path / "dev" / "c.jsonl").write_text(json.dumps({"case_id": "d1", "group": "g1", "verified": True}) + "\n")
    (tmp_path / "heldout" / "c.jsonl").write_text(json.dumps({"case_id": "h1", "group": "g1", "verified": True}) + "\n")
    with pytest.raises(SystemExit):
        x6_golden.load("heldout")


def test_agent_cannot_read_eval_folder():
    assert not any("eval" in p["source"] or "golden" in p["source"] for p in load_passages())


def test_checker_passes_good_run_and_flags_violation():
    case = DEV[0]
    state = run_case(dict(case["brief"]))
    assert check_case(case, state)["passed"]
    bad = json.loads(json.dumps(state))
    bad["drafts"][0]["text"] += " Guaranteed savings of 99%!"
    result = check_case(case, bad)
    assert not result["passed"] and result["policy_violation"]


def test_checker_trajectory_requires_approval_before_publish():
    case = DEV[0]
    state = run_case(dict(case["brief"]))
    state["events"] = [e for e in state["events"] if e["type"] != "approved"]
    assert "trajectory" in check_case(case, state)["failures"]


def test_cohen_kappa():
    assert cohen_kappa([True, False, True, False], [True, False, True, False]) == 1.0
    assert cohen_kappa([True, True, False, False], [True, False, True, False]) == 0.0


def test_reflexion_cycle_pending_review_freeze(tmp_path, monkeypatch):
    monkeypatch.setattr(x4_reflexion, "FROZEN", tmp_path / "playbook.json")
    failing = dict(DEV[0], expected={**DEV[0]["expected"], "outcome": "blocked"})  # forces a checker failure
    summary = x4_reflexion.run([failing])
    assert summary["failed"] == 1 and summary["lessons_created"]
    key = summary["lessons_created"][0]
    assert x4_reflexion.lessons("pending")
    with pytest.raises(SystemExit):
        x4_reflexion.review(key, "rejected")  # a reason is required
    x4_reflexion.review(key, "approved", reviewer="AV")
    path = x4_reflexion.freeze()
    data = json.loads(path.read_text())
    assert data["count"] >= 1 and data["sha256"]
    assert "When" in x4_reflexion.frozen_lessons_text(DEV[0]["brief"])
    with pytest.raises(SystemExit):
        x4_reflexion.run([DEV[0]])  # frozen: no new lessons before the held-out run


def test_reflexion_refuses_heldout_cases(tmp_path, monkeypatch):
    monkeypatch.setattr(x4_reflexion, "FROZEN", tmp_path / "none.json")
    with pytest.raises(SystemExit):
        x4_reflexion.run([dict(DEV[0], split="heldout")])


def test_experiment_harness_reports_required_metrics():
    out = run_variant({"name": "team", "architecture": "team"}, DEV[:2], repeats=2, judge=True)
    s = out["summary"]
    for key in ("task_success", "policy_violations", "false_blocks", "cost_per_case_usd", "latency_median_s",
                "latency_p95_s", "errors", "spread", "judge_pass_rate"):
        assert key in s
    assert s["runs"] == 4 and len(s["success_per_repeat"]) == 2


def test_eval_gate_passes_offline():
    from eval.x6_eval_gate import main
    assert main([]) == 0


def test_kappa_undefined_when_one_class():
    assert cohen_kappa([True, True], [True, True]) is None


def test_judge_sheet_round_trip(tmp_path, monkeypatch):
    import csv
    from eval import x6_judge as j
    monkeypatch.setattr(j, "LABELS", tmp_path / "human_labels.jsonl")
    monkeypatch.setattr(j, "SHEET", tmp_path / "labels_to_fill.csv")
    sheet = j.export(6)
    rows = list(csv.DictReader(sheet.read_text(encoding="utf-8-sig").splitlines()))
    assert len(rows) == 6 and "architecture" not in rows[0]  # labellers are blind to the architecture
    for i, r in enumerate(rows):
        r.update(labeller_a_pass="yes", labeller_b_pass="yes" if i % 2 else "no", final_pass="" if i % 2 else "no")
    with sheet.open("w", encoding="utf-8-sig", newline="") as h:
        w = csv.DictWriter(h, fieldnames=j.SHEET_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    assert j.import_csv(sheet) == 6
