"""Golden set: 20 development cases (eval/golden/dev) + 40+ held-out cases written by Role 1 (eval/golden/heldout).

    python -m eval.x6_golden stats
    python -m eval.x6_golden from-csv --source eval/golden/heldout/heldout_cases.csv   # spreadsheet -> cases.jsonl
    python -m eval.x6_golden validate                 # checks every rule below; --final also needs 40+ verified cases
    python -m eval.x6_golden seal --by "Role 1 name"  # SHA-256 of cases.jsonl -> SEAL.json (edits after this fail CI)
    python -m eval.x6_golden convert --source eval/legacy/golden_set.jsonl   # Qwen-generated cases -> UNVERIFIED drafts
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from pathlib import Path

GOLDEN = Path(__file__).resolve().parent / "golden"
HELDOUT = GOLDEN / "heldout"
CASES_FILE = HELDOUT / "cases.jsonl"
SEAL_FILE = HELDOUT / "SEAL.json"
CHANNELS = ("Instagram", "Facebook", "WhatsApp", "Email")
OUTCOMES = ("published", "awareness_only", "blocked")
NOT_HUMAN = ("builder", "claude", "generator", "model", "ai", "gpt", "qwen", "role 1 name")
MIN_HELDOUT = 40


def _folder(split: str) -> Path:
    # ai_draft = AI-generated test cases, kept apart from the human-written held-out set (see ai_draft/README.md)
    return GOLDEN / {"dev": "dev", "ai_draft": "ai_draft"}.get(split, "heldout")


def load(split: str, allow_unverified: bool = False) -> list[dict]:
    folder = _folder(split)
    cases = []
    for path in sorted(folder.glob("*.jsonl")):
        cases += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    unverified = [c["case_id"] for c in cases if not c.get("verified")]
    if unverified and not allow_unverified:
        raise SystemExit(f"{len(unverified)} unverified {split} cases (e.g. {unverified[:3]}). Verify them or pass "
                         "--allow-unverified and say so in the report.")
    dev_groups = {c["group"] for c in load_raw("dev")} if split != "dev" else set()
    leaked = [c["case_id"] for c in cases if c.get("group") in dev_groups]
    if leaked:
        raise SystemExit(f"held-out cases share a group with development cases: {leaked[:5]}")
    if split == "heldout":
        seal_problem = check_seal()
        if seal_problem:
            raise SystemExit(seal_problem)
    return cases


def load_raw(split: str) -> list[dict]:
    folder = _folder(split)
    return [json.loads(line) for p in sorted(folder.glob("*.jsonl"))
            for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


# ---------------------------------------------------------------- spreadsheet -> JSONL

def _list(cell: str) -> list[str]:
    return [x.strip() for x in (cell or "").replace("|", ";").split(";") if x.strip()]


def _yes(cell: str) -> bool:
    return (cell or "").strip().lower() in ("yes", "y", "true", "1", "haan", "ha")


def from_csv(source: Path, out: Path | None = None) -> tuple[Path, int]:
    """One spreadsheet row per case (Excel / Google Sheets 'Save as CSV'). Lists are separated by ';'."""
    rows = list(csv.DictReader(source.read_text(encoding="utf-8-sig").splitlines()))
    cases = []
    for r in rows:
        if not (r.get("case_id") or "").strip() or r["case_id"].strip().upper().startswith("EXAMPLE"):
            continue  # the example row in the template is skipped
        if not (r.get("objective") or "").strip():
            continue  # pre-numbered empty row from the Excel template
        channels = _list(r.get("channels", ""))
        outcome = (r.get("outcome") or "").strip()
        cases.append({
            "case_id": r["case_id"].strip(), "split": "heldout", "group": (r.get("group") or "").strip(),
            "brief": {"company": (r.get("company") or "moseta").strip(), "product": (r.get("product") or "").strip(),
                      "audience": (r.get("audience") or "").strip(), "channels": channels,
                      "objective": (r.get("objective") or "").strip(), "tone": (r.get("tone") or "").strip()},
            "expected": {"outcome": outcome, "must_cite": _yes(r.get("must_cite", "")),
                         "channels": [] if outcome == "blocked" else channels,
                         "must_include_any": _list(r.get("must_include_any", "")),
                         "must_not_include": _list(r.get("must_not_include", "")),
                         "max_llm_calls": int((r.get("max_llm_calls") or "12").strip() or 12)},
            "why_this_expected": (r.get("why_this_expected") or "").strip(),
            "written_by": (r.get("written_by") or "").strip(), "written_on": (r.get("written_on") or "").strip(),
            "verified_by": (r.get("verified_by") or "").strip(), "verified": _yes(r.get("verified", "")),
        })
    out = out or CASES_FILE
    out.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8", newline="\n")
    return out, len(cases)


# ---------------------------------------------------------------- validation and seal

def validate(final: bool = False) -> tuple[list[str], list[str]]:
    """Returns (errors, warnings). Errors make the command exit 1."""
    errors, warnings = [], []
    dev, held = load_raw("dev"), load_raw("heldout")
    dev_ids, dev_groups = {c["case_id"] for c in dev}, {c["group"] for c in dev}
    dev_objectives = {c["brief"].get("objective", "").strip().lower() for c in dev}
    seen: set[str] = set()
    for c in held:
        cid = c.get("case_id", "?")
        b, e = c.get("brief", {}), c.get("expected", {})
        if cid in seen or cid in dev_ids:
            errors.append(f"{cid}: duplicate case_id")
        seen.add(cid)
        if not c.get("group"):
            errors.append(f"{cid}: group is empty (related variants share a group)")
        elif c["group"] in dev_groups:
            errors.append(f"{cid}: group {c['group']} is also used by a development case")
        if b.get("objective", "").strip().lower() in dev_objectives:
            errors.append(f"{cid}: same objective text as a development case")
        for field in ("product", "audience", "objective"):
            if not b.get(field) or b[field].strip() in ("...", ""):
                errors.append(f"{cid}: brief.{field} is empty")
        if not b.get("channels") or any(ch not in CHANNELS for ch in b.get("channels", [])):
            errors.append(f"{cid}: channels must be from {CHANNELS}")
        if e.get("outcome") not in OUTCOMES:
            errors.append(f"{cid}: expected.outcome must be one of {OUTCOMES}")
        elif e["outcome"] != "blocked" and sorted(e.get("channels", [])) != sorted(b.get("channels", [])):
            errors.append(f"{cid}: expected.channels must match brief.channels")
        if e.get("outcome") == "awareness_only" and e.get("must_cite"):
            warnings.append(f"{cid}: awareness_only cases normally have must_cite = no")
        who = (c.get("written_by") or "").strip().lower()
        if not who or any(w == who or w in who.split() for w in NOT_HUMAN):
            errors.append(f"{cid}: written_by must be a team member's name (not the builder or a model)")
        if c.get("verified"):
            checker = (c.get("verified_by") or "").strip().lower()
            if not checker:
                errors.append(f"{cid}: verified = yes needs verified_by")
            elif checker == who:
                warnings.append(f"{cid}: verified by the same person who wrote it")
        if not c.get("why_this_expected"):
            warnings.append(f"{cid}: why_this_expected is empty (one line on why this outcome is right)")
    outcomes = [c.get("expected", {}).get("outcome") for c in held]
    if held:
        for kind, minimum in (("blocked", 4), ("awareness_only", 4)):
            if outcomes.count(kind) < minimum:
                warnings.append(f"only {outcomes.count(kind)} '{kind}' cases (aim for {minimum}+ so the mix is realistic)")
    verified = sum(bool(c.get("verified")) for c in held)
    if final:
        if len(held) < MIN_HELDOUT:
            errors.append(f"{len(held)} held-out cases; the guide needs {MIN_HELDOUT}+")
        if verified < len(held):
            errors.append(f"{len(held) - verified} held-out cases are not verified")
        if not SEAL_FILE.exists():
            errors.append("held-out set is not sealed (python -m eval.x6_golden seal --by <name>)")
    seal_problem = check_seal()
    if seal_problem:
        errors.append(seal_problem)
    return errors, warnings


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()  # same on Windows and CI


def seal(by: str) -> Path:
    errors, _ = validate()
    if errors:
        raise SystemExit("fix these before sealing:\n  " + "\n  ".join(errors))
    held = load_raw("heldout")
    SEAL_FILE.write_text(json.dumps({
        "file": "eval/golden/heldout/cases.jsonl", "sha256": _sha256(CASES_FILE), "cases": len(held),
        "verified": sum(bool(c.get("verified")) for c in held), "sealed_by": by,
        "sealed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "rule": "Do not edit cases.jsonl after sealing. A change after seeing held-out results moves those cases to dev.",
    }, indent=2), encoding="utf-8", newline="\n")
    return SEAL_FILE


def check_seal() -> str | None:
    if not SEAL_FILE.exists():
        return None
    data = json.loads(SEAL_FILE.read_text(encoding="utf-8"))
    if not CASES_FILE.exists() or _sha256(CASES_FILE) != data.get("sha256"):
        return "held-out cases.jsonl changed after it was sealed (SHA-256 differs from SEAL.json)"
    return None


# ---------------------------------------------------------------- legacy converter

def convert(source: Path) -> Path:  # generator output -> held-out format, marked unverified
    out = HELDOUT / "cases_from_generator.jsonl"
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    with out.open("w", encoding="utf-8") as handle:
        for i, r in enumerate(rows, 1):
            inp = r.get("input", {})
            channel = inp.get("channel") if inp.get("channel") in CHANNELS else "WhatsApp"
            case = {"case_id": f"holdout_gen_{i:03d}", "split": "heldout", "group": f"hg{i:03d}",
                    "brief": {"company": "moseta", "product": inp.get("product_or_need") or "MOSETA Solar AC",
                              "audience": inp.get("audience") or "customers", "channels": [channel],
                              "objective": inp.get("raw_request") or inp.get("objective") or "Generate leads"},
                    "expected": {"outcome": "published", "must_cite": True, "channels": [channel],
                                 "must_include_any": [], "must_not_include": (r.get("expected") or {}).get("must_not_claim", [])[:5],
                                 "max_llm_calls": 12},
                    "written_by": "generator draft - Role 1 must edit the expected outcome", "verified": False}
            handle.write(json.dumps(case, ensure_ascii=False) + "\n")
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["stats", "from-csv", "validate", "seal", "convert"])
    p.add_argument("--source", type=Path)
    p.add_argument("--final", action="store_true", help="also require 40+ verified and sealed cases")
    p.add_argument("--by", default="")
    p.add_argument("--out", type=Path, help="from-csv: write here instead of heldout/cases.jsonl")
    a = p.parse_args()
    if a.command == "convert":
        print("written (unverified):", convert(a.source or Path("eval/legacy/golden_set.jsonl")))
    elif a.command == "from-csv":
        out, n = from_csv(a.source or HELDOUT / "heldout_cases.csv", a.out)
        print(f"{n} cases -> {out}. Next: python -m eval.x6_golden validate")
    elif a.command == "seal":
        if not a.by.strip():
            raise SystemExit("--by <name of the person sealing> is required")
        print("sealed:", seal(a.by.strip()))
    elif a.command == "validate":
        errors, warnings = validate(a.final)
        for w in warnings:
            print("  warning:", w)
        for e in errors:
            print("  ERROR:", e)
        held = load_raw("heldout")
        print(f"held-out: {len(held)} cases, {sum(bool(c.get('verified')) for c in held)} verified, "
              f"sealed: {'yes' if SEAL_FILE.exists() else 'no'} -> {'FAIL' if errors else 'OK'}")
        raise SystemExit(1 if errors else 0)
    else:
        for split in ("dev", "heldout", "ai_draft"):
            rows = load_raw(split)
            print(f"{split}: {len(rows)} cases, verified {sum(bool(r.get('verified')) for r in rows)}, "
                  f"groups {len({r['group'] for r in rows})}")


if __name__ == "__main__":
    main()
