"""Memory-on vs memory-off comparison (minimum bar: Memory).

    python -m eval.memory.x4_memory_compare            # uses the provider in x_config.yaml
    $env:MARKETMIND_PROVIDER="fake"; python -m eval.memory.x4_memory_compare   # offline check

Setup: the company has stored brand preferences (must include a call to action, avoid a word) and one earlier
approved campaign. The same briefs run with memory on and off. Measured by code, not by a judge:
  preference_adherence - share of drafts that contain every must_include text and no avoid text
  first_pass_rate      - share of cases whose first draft passed the critic (no rewrite needed)
  repeat_similarity    - word overlap (Jaccard) between new drafts and the earlier campaign (lower = less repetition)
  published, llm_calls, latency
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from marketmind import x4_memory as memory
from marketmind.x4_headless import run_case

RESULTS = Path(__file__).resolve().parents[1] / "results"
COMPANY = "memtest-moseta"
PREFS = [("must_include", "Reply YES for a free consultation"), ("avoid", "cheapest")]
EARLIER = "Beat the heat with MOSETA Solar AC. Solar-ready hybrid AC/DC cooling for your home."
BRIEFS = [
    {"company": COMPANY, "product": "MOSETA Solar AC", "audience": a, "channels": ch, "objective": "Generate leads"}
    for a, ch in [("homeowners", ["WhatsApp"]), ("schools and colleges", ["Email"]), ("small offices", ["Instagram"]),
                  ("builders", ["Facebook"]), ("homeowners with high bills", ["Instagram", "WhatsApp"]),
                  ("ESG teams", ["Email"])]]


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def setup_memory() -> None:
    memory.store().forget_company(COMPANY, actor="experiment")
    for kind, text in PREFS:
        memory.add_preference(COMPANY, kind, text, actor="experiment")
    memory.store().put(("episodes", COMPANY), "earlier", {"product": "MOSETA Solar AC", "channels": ["Instagram"],
                                                           "first_lines": [EARLIER], "post_ids": []}, ttl_days=365)


def score(states: list[dict]) -> dict:
    drafts = [d for s in states for d in s.get("drafts", [])]
    adherent = [d for d in drafts if all(t.lower() in d["text"].lower() for k, t in PREFS if k == "must_include")
                and not any(t.lower() in d["text"].lower() for k, t in PREFS if k == "avoid")]
    first_pass = [s for s in states if next((e for e in s["events"] if e["type"] == "critic"), {}).get("issues") == []]
    earlier = _words(EARLIER)
    sims = [len(_words(d["text"]) & earlier) / len(_words(d["text"]) | earlier) for d in drafts if d.get("text")]
    return {"cases": len(states), "drafts": len(drafts),
            "preference_adherence": round(len(adherent) / max(len(drafts), 1), 3),
            "first_pass_rate": round(len(first_pass) / max(len(states), 1), 3),
            "repeat_similarity": round(sum(sims) / max(len(sims), 1), 3),
            "published": sum(bool(s.get("published")) for s in states),
            "llm_calls": sum(s["usage"]["llm_calls"] for s in states),
            "median_latency_s": sorted(s["latency_s"] for s in states)[len(states) // 2]}


def main() -> list[dict]:
    setup_memory()
    rows = []
    for setting in ("on", "off"):
        os.environ["MARKETMIND_MEMORY"] = setting
        states = [run_case(dict(b)) for b in BRIEFS]
        rows.append({"memory": setting, **score(states)})
    os.environ.pop("MARKETMIND_MEMORY", None)
    memory.store().forget_company(COMPANY, actor="experiment")
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"memory_compare_{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    keys = list(rows[0])
    print("| " + " | ".join(keys) + " |\n|" + "---|" * len(keys))
    for r in rows:
        print("| " + " | ".join(str(r[k]) for k in keys) + " |")
    print(f"\nsaved {out}")
    return rows


if __name__ == "__main__":
    main()
