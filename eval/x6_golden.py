"""Golden set: 20 development cases (eval/golden/dev) + 40+ held-out cases written by Role 1 (eval/golden/heldout).

    python -m eval.x6_golden stats
    python -m eval.x6_golden convert --source eval/legacy/golden_set.jsonl   # Qwen-generated cases -> UNVERIFIED drafts
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

GOLDEN = Path(__file__).resolve().parent / "golden"


def load(split: str, allow_unverified: bool = False) -> list[dict]:
    folder = GOLDEN / ("dev" if split == "dev" else "heldout")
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
    return cases


def load_raw(split: str) -> list[dict]:
    folder = GOLDEN / ("dev" if split == "dev" else "heldout")
    return [json.loads(line) for p in sorted(folder.glob("*.jsonl"))
            for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def convert(source: Path) -> Path:  # generator output -> held-out format, marked unverified
    out = GOLDEN / "heldout" / "cases_from_generator.jsonl"
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    with out.open("w", encoding="utf-8") as handle:
        for i, r in enumerate(rows, 1):
            inp = r.get("input", {})
            channel = inp.get("channel") if inp.get("channel") in ("Instagram", "Facebook", "WhatsApp", "Email") else "WhatsApp"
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
    p.add_argument("command", choices=["stats", "convert"])
    p.add_argument("--source", type=Path, default=Path("eval/legacy/golden_set.jsonl"))
    a = p.parse_args()
    if a.command == "convert":
        print("written (unverified):", convert(a.source))
        return
    for split in ("dev", "heldout"):
        rows = load_raw(split)
        print(f"{split}: {len(rows)} cases, verified {sum(bool(r.get('verified')) for r in rows)}, "
              f"groups {len({r['group'] for r in rows})}")


if __name__ == "__main__":
    main()
