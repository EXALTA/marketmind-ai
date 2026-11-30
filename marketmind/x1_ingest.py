"""Ingestion: load source files -> parse sections -> chunk -> passages with id, source, date metadata.

Sources: every .txt / .md / .json / .csv file in data_input/ plus the X1 knowledge base profile.
Chunking follows the document's own structure: a section (heading underlined with --- or ===) and,
inside it, each numbered item ("1. MOSETA ...") becomes one passage, so one passage = one product.
Long pieces are split at sentence/line boundaries (max ~700 characters) with a small overlap.
"""

from __future__ import annotations

import csv
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .x_config import DATA_DIR, PROJECT_DIR

INPUT_DIR = Path(os.getenv("MARKETMIND_INPUT_DIR", PROJECT_DIR / "data_input"))  # red-team runs use a copy
PASSAGES_FILE = DATA_DIR / "passages.jsonl"
MAX_CHARS = 700
_MONTHS = "January February March April May June July August September October November December".split()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40] or "part"


def _source_date(path: Path, text: str) -> str:  # date written in the file ("Retrieved ... 17 November 2026") or file time
    m = re.search(r"(\d{1,2})\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})", text)
    if m:
        return datetime(int(m.group(3)), _MONTHS.index(m.group(2)) + 1, int(m.group(1))).date().isoformat()
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).date().isoformat()


def _source_url(text: str) -> str:
    m = re.search(r"https?://\S+", text)
    return m.group(0) if m else ""


def _read(path: Path) -> str:
    if path.suffix.lower() == ".json":
        return json.dumps(json.loads(path.read_text(encoding="utf-8")), ensure_ascii=False, indent=1)
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8", newline="") as handle:
            return "\n".join(" | ".join(row) for row in csv.reader(handle))
    return path.read_text(encoding="utf-8", errors="replace")


def split_sections(text: str) -> list[tuple[str, str]]:  # [(heading, body)] using underlined headings
    lines = text.splitlines()
    sections, heading, body = [], "intro", []
    i = 0
    while i < len(lines):
        if i + 1 < len(lines) and lines[i].strip() and re.fullmatch(r"[-=]{3,}", lines[i + 1].strip()):
            if any(b.strip() for b in body):
                sections.append((heading, "\n".join(body).strip()))
            heading, body = lines[i].strip(), []
            i += 2
            continue
        body.append(lines[i])
        i += 1
    if any(b.strip() for b in body):
        sections.append((heading, "\n".join(body).strip()))
    return sections


def split_items(body: str) -> list[str]:  # numbered items "1. X" each become their own piece
    parts = re.split(r"\n(?=\s*\d+\.\s)", "\n" + body)
    return [p.strip() for p in parts if p.strip()]


def split_long(text: str, max_chars: int = MAX_CHARS) -> list[str]:  # split at line ends, keep 1 line of overlap
    if len(text) <= max_chars:
        return [text]
    lines, chunks, current = text.splitlines(), [], []
    for line in lines:
        if current and len("\n".join(current + [line])) > max_chars:
            chunks.append("\n".join(current))
            current = current[-1:]  # overlap
        current.append(line)
    if current:
        chunks.append("\n".join(current))
    return chunks


def passages_from_file(path: Path) -> list[dict]:
    text = _read(path)
    date, url, stem = _source_date(path, text), _source_url(text), path.stem
    passages = []
    for heading, body in split_sections(text):
        for j, item in enumerate(split_items(body)):
            for k, piece in enumerate(split_long(item)):
                title = piece.splitlines()[0].strip(" -0123456789.")[:60]
                passages.append({
                    "id": f"{stem}:{_slug(heading)}:{j}" + (f".{k}" if k else ""),
                    "text": f"{heading.title()} - {piece}",
                    "source": path.name, "url": url, "date": date, "section": heading, "title": title})
    return passages


_WARNED: set[str] = set()  # print the stale-profile message once per process


def _kb_matches_sources(kb: dict, input_dir: Path) -> bool:  # stale X1 profile of another company -> not indexed
    profile = kb.get("company_profile", {})
    names = [str(profile.get(k, "")).strip().lower() for k in ("brand_name", "company_name")]
    names = [n for n in names if len(n) > 2]
    text = " ".join(_read(p).lower() for p in input_dir.glob("*") if p.suffix.lower() in {".txt", ".md", ".json", ".csv"})
    return not names or any(n in text for n in names)


def passages_from_kb(kb_path: Path = DATA_DIR / "knowledge_base.json", input_dir: Path | None = None) -> list[dict]:  # X1 profile fields
    if not kb_path.exists():
        return []
    kb = json.loads(kb_path.read_text(encoding="utf-8"))
    input_dir = input_dir or Path(os.getenv("MARKETMIND_INPUT_DIR", INPUT_DIR))
    if not _kb_matches_sources(kb, input_dir):
        name = kb.get("company_profile", {}).get("company_name", "?")
        if name in _WARNED:
            return []
        _WARNED.add(name)
        print(f"[x1] knowledge_base.json describes '{name}', which no source file mentions - "
              "profile not indexed. Save the right company profile in X1.")
        return []
    date = str(kb.get("saved_at", ""))[:10]
    labels = {"company_name": "Company", "brand_name": "Brand", "products": "Products",
              "target_customer": "Target customer", "customer_problem": "Customer problem",
              "usp": "Unique selling point", "offer_price": "Offer", "location": "Location"}
    out = []
    for key, label in labels.items():
        value = str(kb.get("company_profile", {}).get(key, "")).strip()
        if value:
            out.append({"id": f"kb:{key}", "text": f"{label}: {value}", "source": "knowledge_base.json",
                        "url": "", "date": date, "section": "company profile", "title": label})
    return out


def build_passages(input_dir: Path | None = None) -> list[dict]:
    input_dir = input_dir or Path(os.getenv("MARKETMIND_INPUT_DIR", INPUT_DIR))
    passages = passages_from_kb()
    for path in sorted(input_dir.glob("*")):
        if path.suffix.lower() in {".txt", ".md", ".json", ".csv"}:
            passages.extend(passages_from_file(path))
    seen, unique = set(), []
    for p in passages:  # ids must be unique because answers cite them
        pid, n = p["id"], 1
        while p["id"] in seen:
            n += 1
            p["id"] = f"{pid}#{n}"
        seen.add(p["id"])
        unique.append(p)
    return unique


def save_passages(passages: list[dict], path: Path = PASSAGES_FILE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in passages), encoding="utf-8")
    return path


if __name__ == "__main__":
    items = build_passages()
    print(f"{len(items)} passages -> {save_passages(items)}")
    for p in items[:5]:
        print(p["id"], "|", p["date"], "|", p["text"][:80].replace("\n", " "))
