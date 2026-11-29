"""Step 2: ingestion metadata, RRF, hybrid search with cited ids, Recall@5 gate."""

from marketmind.x1_ingest import build_passages
from marketmind.x3_retrieval import get_passage, rewrite_queries, rrf, search
from eval.retrieval.x3_recall_at_k import evaluate, load_queries


def test_passages_have_unique_ids_and_metadata():
    ps = build_passages()
    assert len({p["id"] for p in ps}) == len(ps)
    assert all(p["source"] and p["date"] and p["text"] for p in ps)


def test_one_passage_per_product():
    ps = build_passages()
    ods = [p for p in ps if "Moto pi ODS" in p["text"]]
    assert len(ods) == 1 and "70,000" in ods[0]["text"]


def test_rrf_rewards_agreement():
    fused = rrf([[1, 2, 3], [2, 1, 4]], k=60)
    assert max(fused, key=fused.get) in (1, 2) and fused[4] < fused[2]


def test_query_rewrite_adds_source_vocabulary():
    assert any("investment" in q for q in rewrite_queries("price of ODS"))


def test_search_returns_citable_passages():
    results = search("price of the Moto pi ODS", top_k=3)
    assert results and "Moto pi ODS" in results[0]["text"]
    assert get_passage(results[0]["id"])["id"] == results[0]["id"]
    assert set(results[0]["pipeline"]) == {"mode", "queries", "embedder", "reranker"}


def test_recall_at_5_gate():  # CI fails if retrieval quality drops
    row = evaluate({"name": "hybrid", "mode": "hybrid", "rerank": True, "multi_query": True}, load_queries(), 5)
    assert row["recall@5"] >= 0.85
