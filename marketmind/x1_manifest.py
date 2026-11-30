"""Source manifest (X1): source_declarations.yaml + SHA-256 of each file -> source_manifest.json.

    python -m marketmind.x1_manifest            # write source_manifest.json
    python -m marketmind.x1_manifest --check    # exit 1 if a file changed or a data_input file is undeclared

Every file in data_input/ must be declared (owner, licence, date, version). The SHA-256 shows which exact
version of each source produced a result. Adapted from Damini Shrawan's src/mm/manifest.py.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys

import yaml

from .x_config import PROJECT_DIR

DECLARATIONS = PROJECT_DIR / "source_declarations.yaml"
MANIFEST = PROJECT_DIR / "source_manifest.json"
REQUIRED = ("path", "brand", "source_type", "owner", "licence", "source_date", "version")


def sha256_text(path) -> str:  # line endings normalised, so a Windows checkout (CRLF) gives the same hash as CI
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def build() -> dict:
    entries = yaml.safe_load(DECLARATIONS.read_text(encoding="utf-8"))["sources"]
    problems = [f"{e.get('path', '?')}: missing {k}" for e in entries for k in REQUIRED if not e.get(k)]
    declared = {e["path"] for e in entries}
    on_disk = {f"data_input/{p.name}" for p in (PROJECT_DIR / "data_input").glob("*") if p.is_file()}
    problems += [f"{p}: in data_input/ but not declared in source_declarations.yaml" for p in sorted(on_disk - declared)]
    problems += [f"{p}: declared but missing" for p in sorted(declared) if not (PROJECT_DIR / p).exists()]
    if problems:
        raise SystemExit("source manifest problems:\n  " + "\n  ".join(problems))
    sources = [{**{k: e[k] for k in REQUIRED}, **({"note": e["note"]} if e.get("note") else {}),
                "sha256": sha256_text(PROJECT_DIR / e["path"])}
               for e in sorted(entries, key=lambda e: e["path"])]
    return {"schema_version": "marketmind-source-manifest-1.0", "sources": sources,
            "unconfirmed": [s["path"] for s in sources if "TEAM: confirm" in f"{s['owner']} {s['licence']}"]}


def render(manifest: dict) -> str:
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    text = render(build())
    if a.check:
        if not MANIFEST.exists() or MANIFEST.read_text(encoding="utf-8").replace("\r\n", "\n") != text:
            print("source_manifest.json is out of date: run python -m marketmind.x1_manifest and commit it")
            sys.exit(1)
        unconfirmed = json.loads(text)["unconfirmed"]
        print("source_manifest.json is up to date" + (f" ({len(unconfirmed)} owner/licence fields still to confirm)"
                                                       if unconfirmed else ""))
        return
    MANIFEST.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {MANIFEST}")


if __name__ == "__main__":
    main()
