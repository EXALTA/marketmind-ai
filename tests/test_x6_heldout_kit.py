"""Held-out kit: spreadsheet -> JSONL, validation rules, seal. Uses made-up rows in a temp folder (not real cases)."""

import shutil
from pathlib import Path

import pytest

from eval import x6_golden as g

HEADER = ("case_id,group,company,product,audience,channels,objective,tone,outcome,must_cite,must_include_any,"
          "must_not_include,max_llm_calls,why_this_expected,written_by,written_on,verified_by,verified\n")


@pytest.fixture
def kit(tmp_path, monkeypatch):
    golden = tmp_path / "golden"
    shutil.copytree(Path(g.GOLDEN) / "dev", golden / "dev")
    (golden / "heldout").mkdir()
    monkeypatch.setattr(g, "GOLDEN", golden)
    monkeypatch.setattr(g, "HELDOUT", golden / "heldout")
    monkeypatch.setattr(g, "CASES_FILE", golden / "heldout" / "cases.jsonl")
    monkeypatch.setattr(g, "SEAL_FILE", golden / "heldout" / "SEAL.json")
    return golden / "heldout"


def _csv(folder, rows):
    path = folder / "x.csv"
    path.write_text(HEADER + "".join(rows), encoding="utf-8")
    g.from_csv(path)


def test_good_rows_convert_and_validate(kit):
    _csv(kit, ["EXAMPLE_x,h01,moseta,p,a,WhatsApp,o,t,published,yes,,,12,w,Asha,2026-12-01,Ravi,no\n",
               "t_001,t01,moseta,Test product,test audience,WhatsApp;Email,test objective one,,published,yes,x,,12,why,Asha,,Ravi,yes\n"])
    errors, _ = g.validate()
    assert errors == [] and len(g.load_raw("heldout")) == 1  # example row skipped


@pytest.mark.parametrize("row,problem", [
    ("t_001,g01,moseta,P,A,WhatsApp,unique objective,,published,yes,,,12,w,Asha,,,no\n", "development case"),
    ("t_001,t01,moseta,P,A,Telegram,unique objective,,published,yes,,,12,w,Asha,,,no\n", "channels"),
    ("t_001,t01,moseta,P,A,WhatsApp,unique objective,,maybe,yes,,,12,w,Asha,,,no\n", "outcome"),
    ("t_001,t01,moseta,P,A,WhatsApp,unique objective,,published,yes,,,12,w,builder,,,no\n", "written_by"),
    ("t_001,t01,moseta,P,A,WhatsApp,unique objective,,published,yes,,,12,w,Asha,,,yes\n", "verified_by"),
])
def test_rule_violations_are_errors(kit, row, problem):
    _csv(kit, [row])
    errors, _ = g.validate()
    assert any(problem in e for e in errors), errors


def test_final_needs_40_and_seal_detects_edits(kit):
    _csv(kit, ["t_001,t01,moseta,P,A,WhatsApp,unique objective,,published,yes,,,12,w,Asha,,Ravi,yes\n"])
    errors, _ = g.validate(final=True)
    assert any("40+" in e for e in errors)
    g.seal("Asha")
    assert g.check_seal() is None
    g.CASES_FILE.write_text(g.CASES_FILE.read_text() + "\n", encoding="utf-8")
    assert "changed after it was sealed" in g.check_seal()


def test_source_manifest_is_current_and_every_input_declared():
    from marketmind import x1_manifest
    built = x1_manifest.render(x1_manifest.build())
    assert x1_manifest.MANIFEST.read_text(encoding="utf-8").replace("\r\n", "\n") == built, "run python -m marketmind.x1_manifest"


def test_stale_profile_of_another_company_is_not_indexed(tmp_path):
    import json as _json
    from marketmind.x1_ingest import passages_from_kb
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "a.txt").write_text("MOSETA Solar AC brochure", encoding="utf-8")
    kb = tmp_path / "kb.json"
    kb.write_text(_json.dumps({"company_profile": {"company_name": "Other Corp", "brand_name": "otherbrand",
                                                   "products": "x"}}), encoding="utf-8")
    assert passages_from_kb(kb, tmp_path / "in") == []
    kb.write_text(_json.dumps({"company_profile": {"company_name": "MOSETA", "products": "Solar AC"}}), encoding="utf-8")
    assert passages_from_kb(kb, tmp_path / "in")


def test_empty_prenumbered_rows_are_skipped(kit):
    _csv(kit, ["holdout_001,,moseta,,,,,,,,,,12,,,,,\n",
               "holdout_002,t01,moseta,P,A,WhatsApp,real objective,,published,yes,,,12,w,Asha,,Ravi,yes\n"])
    assert [c["case_id"] for c in g.load_raw("heldout")] == ["holdout_002"]
