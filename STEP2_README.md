# Step 2 - Retrieval (minimum bar: Retrieval)

- `marketmind/x1_ingest.py`: loads data_input/ files + X1 profile; splits by section and numbered item
  (one passage per product); keeps id, source file, URL, date, section.
- `marketmind/x3_retrieval.py`: BM25 + dense vectors (bge-small on CPU) fused with Reciprocal Rank Fusion,
  cross-encoder reranker (ms-marco-MiniLM), multi-query rewriting into source vocabulary
  (optional LLM rewrite). Every result has a passage id that drafts must cite (the step-1 critic checks it).
- `eval/retrieval/queries.jsonl`: 32 labelled queries (DRAFT labels - the evaluation lead must verify and
  set "verified": true).
- `eval/retrieval/recall_at_k.py`: Recall@5 / Hit@5 / MRR for 5 configurations, each changing one thing.

## Run
    python -m marketmind.ingest                 # rebuild passages after adding files to data_input/
    python -m eval.retrieval.x3_recall_at_k        # writes eval/results/retrieval_*.md for the report

The first run downloads the two small models (~150 MB). For the numbers you report, set
`allow_fallbacks: false` in marketmind/x_config.yaml so the run fails instead of silently using the
offline fallbacks (LSA embeddings / overlap reranker) that CI uses.

## Results written offline here (fallbacks, for reference only)
| config | recall@5 | hit@5 | MRR |
|---|---|---|---|
| bm25 | 0.901 | 0.938 | 0.917 |
| dense (LSA fallback) | 0.901 | 0.938 | 0.898 |
| hybrid_rrf | 0.932 | 0.969 | 0.92 |
| hybrid_rrf+rerank (overlap fallback) | 0.932 | 0.969 | 0.928 |
| +multiquery | 0.932 | 0.969 | 0.928 |
