"""Recall@k on the labelled retrieval queries, comparing retrieval configurations.

    python -m eval.retrieval.x3_recall_at_k            # all configurations, k = 5
    python -m eval.retrieval.x3_recall_at_k --k 3
    python -m eval.retrieval.x3_recall_at_k --queries eval/retrieval/queries_damini.jsonl   # labels written by
        Damini (team member 4), independently of this retriever: a check that the builder's labels are not too easy

A passage is relevant when it contains one of the query's relevant_phrases (labels survive re-chunking).
Recall@k  = share of a query's relevant passages found in the top k (averaged over queries)
Hit@k     = share of queries with at least one relevant passage in the top k
MRR       = mean reciprocal rank of the first relevant passage
Results are written to eval/results/retrieval_<timestamp>.json and .md for the evaluation report.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from marketmind.x3_retrieval import load_passages, search

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"

CONFIGS = [  # each row changes one thing compared with the row before it
    {"name": "bm25", "mode": "bm25", "rerank": False, "multi_query": False},
    {"name": "dense", "mode": "dense", "rerank": False, "multi_query": False},
    {"name": "hybrid_rrf", "mode": "hybrid", "rerank": False, "multi_query": False},
    {"name": "hybrid_rrf+rerank", "mode": "hybrid", "rerank": True, "multi_query": False},
    {"name": "hybrid_rrf+rerank+multiquery", "mode": "hybrid", "rerank": True, "multi_query": True},
]


def load_queries(path: Path = HERE / "queries.jsonl") -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def relevant_ids(query: dict, passages) -> set[str]:
    phrases = [p.lower() for p in query["relevant_phrases"]]
    return {p["id"] for p in passages if any(ph in p["text"].lower() for ph in phrases)}


def evaluate(config: dict, queries: list[dict], k: int) -> dict:
    passages = load_passages()
    recalls, hits, rr, misses, pipeline = [], 0, [], [], None
    for q in queries:
        rel = relevant_ids(q, passages)
        results = search(q["query"], top_k=k, mode=config["mode"], rerank=config["rerank"],
                         multi_query=config["multi_query"])
        pipeline = results[0]["pipeline"] if results else pipeline
        got = [r["id"] for r in results]
        found = rel & set(got)
        recalls.append(len(found) / len(rel) if rel else 0.0)
        hits += bool(found)
        first = next((i for i, pid in enumerate(got) if pid in rel), None)
        rr.append(1 / (first + 1) if first is not None else 0.0)
        if not found:
            misses.append({"qid": q["qid"], "query": q["query"], "top": got[:3]})
    n = len(queries)
    return {"config": config["name"], f"recall@{k}": round(sum(recalls) / n, 3), f"hit@{k}": round(hits / n, 3),
            "mrr": round(sum(rr) / n, 3), "queries": n, "pipeline": pipeline, "misses": misses}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--queries", type=Path, default=HERE / "queries.jsonl")
    args = parser.parse_args()
    queries = load_queries(args.queries)
    rows = [evaluate(c, queries, args.k) for c in CONFIGS]
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (RESULTS / f"retrieval_{args.queries.stem}_{stamp}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    lines = [f"| config | recall@{args.k} | hit@{args.k} | MRR | embedder | reranker |", "|---|---|---|---|---|---|"]
    for r in rows:
        p = r["pipeline"] or {}
        lines.append(f"| {r['config']} | {r[f'recall@{args.k}']} | {r[f'hit@{args.k}']} | {r['mrr']} | "
                     f"{p.get('embedder')} | {p.get('reranker')} |")
    table = "\n".join(lines)
    (RESULTS / f"retrieval_{args.queries.stem}_{stamp}.md").write_text(table + "\n", encoding="utf-8")
    print(table)
    print(f"\n{len(queries)} queries. Misses per config:")
    for r in rows:
        print(f"  {r['config']}: {[m['qid'] for m in r['misses']]}")
    if any((r["pipeline"] or {}).get("embedder") == "lsa-fallback" for r in rows):
        print("\nNOTE: offline fallbacks were used. Install sentence-transformers for the numbers you report.")


if __name__ == "__main__":
    main()
