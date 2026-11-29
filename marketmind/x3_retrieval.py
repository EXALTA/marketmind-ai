"""Retrieval (step-1 version): BM25 over knowledge-base passages with ids and source metadata.

Step 2 replaces search() with hybrid BM25 + vectors (RRF), a reranker and multi-query.
The function signature stays the same, so the graph does not change.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from functools import lru_cache

from .x_config import DATA_DIR

KB_FILE = DATA_DIR / "knowledge_base.json"
STOP = set("a an and are as at be by for from has have in is it its of on or our that the this to with you your".split())
FIELDS = {"company_name": "Company", "brand_name": "Brand", "products": "Products", "target_customer": "Target customer",
          "customer_problem": "Customer problem", "usp": "Unique selling point", "offer_price": "Offer",
          "location": "Location", "restrictions": "Claims to avoid"}


def tokenize(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]


@lru_cache(maxsize=1)
def load_passages() -> tuple[dict, ...]:  # passages: id, text, source, date
    kb = json.loads(KB_FILE.read_text(encoding="utf-8"))
    date = kb.get("saved_at", "")
    passages = []
    for key, label in FIELDS.items():
        value = str(kb.get("company_profile", {}).get(key, "")).strip()
        if value and key != "restrictions":
            passages.append({"id": f"kb:{key}", "text": f"{label}: {value}", "source": "knowledge_base.json", "date": date})
    text = re.sub(r"\s+", " ", kb.get("source_text", "")).strip()
    for i in range(0, len(text), 380):
        chunk = text[max(0, i - 60): i + 380].strip()
        if chunk:
            passages.append({"id": f"kb:source:{i // 380}", "text": chunk, "source": "source_text", "date": date})
    return tuple(passages)


def search(query: str, top_k: int = 5) -> list[dict]:  # BM25 ranking; returns passages with a score
    passages = load_passages()
    docs = [tokenize(p["text"]) for p in passages]
    n = len(docs)
    avg = sum(len(d) for d in docs) / max(n, 1)
    df = Counter(w for d in docs for w in set(d))
    q = tokenize(query)
    results = []
    for passage, words in zip(passages, docs):
        tf = Counter(words)
        score = 0.0
        for w in q:
            if tf[w]:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                score += idf * tf[w] * 2.5 / (tf[w] + 1.5 * (0.25 + 0.75 * len(words) / avg))
        if score > 0:
            results.append({**passage, "score": round(score, 4)})
    return sorted(results, key=lambda r: r["score"], reverse=True)[:top_k]
