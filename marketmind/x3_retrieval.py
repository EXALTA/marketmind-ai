"""Hybrid retrieval: BM25 + dense vectors fused with Reciprocal Rank Fusion, then a cross-encoder reranker,
with one query-side technique (multi-query rewriting). Answers cite passage ids.

Components and their fallbacks (the fallback actually used is reported in every result as `pipeline`):
  dense    : sentence-transformers model (config retrieval.embedding_model, default BAAI/bge-small-en-v1.5)
             fallback "lsa": TF-IDF character n-grams + TruncatedSVD (scikit-learn) - offline/CI only
  store    : Chroma (if installed and retrieval.vector_store == "chroma"), else in-memory numpy cosine
  reranker : sentence-transformers CrossEncoder (default cross-encoder/ms-marco-MiniLM-L-6-v2)
             fallback "overlap": query-term coverage score - offline/CI only
  multi-query: rule-based rewrite into website vocabulary + optional LLM rewrite (config)
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from functools import lru_cache

import numpy as np

from .x_config import DATA_DIR, load_config
from .x1_ingest import PASSAGES_FILE, build_passages, save_passages

STOP = set(("a an and are as at be by for from has have i in is it its me of on or our that the this to "
            "what which with you your do does can how about tell".split()))

REWRITES = {  # colloquial words -> words used in the source documents (query rewriting)
    "price": ["investment", "inr", "gst"], "cost": ["investment", "inr"], "costs": ["investment", "inr"],
    "saving": ["energy reduction", "payback"], "savings": ["energy reduction", "payback"],
    "save": ["energy reduction"], "bill": ["electricity consumption"], "bills": ["electricity consumption"],
    "roi": ["payback", "roi period"], "return": ["payback", "roi"], "efficiency": ["iseer"],
    "rating": ["iseer"], "warranty": ["warranty", "life"], "noise": ["noise", "db"], "noisy": ["noise", "db"],
    "windmill": ["wind turbine"], "customers": ["customer groups", "customers"], "contact": ["phone", "email"],
    "complaint": ["complaint registration", "service"], "school": ["institutions", "schools"],
    "office": ["commercial", "offices"], "farm": ["farms", "water pumping"], "village": ["village electrification"],
}


def tokenize(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower()) if w not in STOP and len(w) > 1]


def settings() -> dict:
    defaults = {"mode": "hybrid", "rerank": True, "multi_query": True, "llm_rewrite": False, "rrf_k": 60,
                "candidates": 20, "embedding_model": "BAAI/bge-small-en-v1.5",
                "reranker_model": "cross-encoder/ms-marco-MiniLM-L-6-v2", "vector_store": "memory",
                "allow_fallbacks": True}
    import os
    merged = {**defaults, **(load_config().get("retrieval") or {})}
    if os.getenv("MARKETMIND_VECTOR_STORE"):  # docker compose sets chroma
        merged["vector_store"] = os.environ["MARKETMIND_VECTOR_STORE"]
    if os.getenv("MARKETMIND_ALLOW_FALLBACKS"):  # "false" in the real-model workflow: fail instead of silently using LSA
        merged["allow_fallbacks"] = os.environ["MARKETMIND_ALLOW_FALLBACKS"].lower() in ("1", "true", "on", "yes")
    return merged


def models_in_use() -> dict:  # printed by the real-model workflow as evidence of which retriever produced the numbers
    embedder, _, store = _dense_index()
    return {"embedder": embedder.name, "reranker": _reranker().name, "vector_store": store}


# ---------------------------------------------------------------- index

@lru_cache(maxsize=1)
def load_passages() -> tuple[dict, ...]:
    if not PASSAGES_FILE.exists():
        save_passages(build_passages())
    return tuple(json.loads(line) for line in PASSAGES_FILE.read_text(encoding="utf-8").splitlines() if line)


def rebuild_index() -> int:  # call after new files are added to data_input/
    save_passages(build_passages())
    for cached in (load_passages, _bm25_stats, _dense_index):
        cached.cache_clear()
    return len(load_passages())


@lru_cache(maxsize=1)
def _bm25_stats():
    docs = [tokenize(p["text"]) for p in load_passages()]
    df = Counter(w for d in docs for w in set(d))
    avg = sum(len(d) for d in docs) / max(len(docs), 1)
    return docs, df, avg


def bm25_scores(query: str, k1: float = 1.5, b: float = 0.75) -> np.ndarray:
    docs, df, avg = _bm25_stats()
    n, q = len(docs), tokenize(query)
    scores = np.zeros(n)
    for i, words in enumerate(docs):
        tf = Counter(words)
        for w in q:
            if tf[w]:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                scores[i] += idf * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * len(words) / avg))
    return scores


class _LSAEmbedder:  # offline fallback so tests/CI run without downloading a model
    name = "lsa-fallback"

    def __init__(self, texts: list[str]):
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        matrix = self.vec.fit_transform(texts)
        self.svd = TruncatedSVD(n_components=min(64, matrix.shape[0] - 1, matrix.shape[1] - 1), random_state=0)
        self.svd.fit(matrix)

    def encode(self, texts: list[str]) -> np.ndarray:
        out = self.svd.transform(self.vec.transform(texts))
        return out / (np.linalg.norm(out, axis=1, keepdims=True) + 1e-9)


class _STEmbedder:
    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)
        self.name = model_name

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(texts, normalize_embeddings=True))


@lru_cache(maxsize=1)
def _dense_index():
    cfg, texts = settings(), [p["text"] for p in load_passages()]
    try:
        embedder = _STEmbedder(cfg["embedding_model"])
    except Exception:
        if not cfg["allow_fallbacks"]:
            raise
        embedder = _LSAEmbedder(texts)
    matrix = embedder.encode(texts)
    store = "memory"
    if cfg["vector_store"] == "chroma":
        store = _sync_chroma(embedder.name, matrix)
    return embedder, matrix, store


def _sync_chroma(model_name: str, matrix: np.ndarray) -> str:  # optional: keep a copy in Chroma (docker compose)
    try:
        import os
        import chromadb
        host = os.getenv("CHROMA_HOST")
        client = chromadb.HttpClient(host=host, port=int(os.getenv("CHROMA_PORT", "8000"))) if host else \
            chromadb.PersistentClient(path=str(DATA_DIR / "chroma"))
        col = client.get_or_create_collection("passages", metadata={"embedding_model": model_name})
        ps = load_passages()
        col.upsert(ids=[p["id"] for p in ps], embeddings=matrix.tolist(), documents=[p["text"] for p in ps],
                   metadatas=[{"source": p["source"], "date": p["date"], "section": p["section"]} for p in ps])
        return "chroma"
    except Exception:
        return "memory"


def dense_scores(query: str) -> np.ndarray:
    embedder, matrix, _ = _dense_index()
    return matrix @ embedder.encode([query])[0]


# ---------------------------------------------------------------- fusion, rewriting, reranking

def rrf(rankings: list[list[int]], k: int = 60) -> dict[int, float]:  # Reciprocal Rank Fusion
    fused: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking):
            fused[idx] = fused.get(idx, 0.0) + 1.0 / (k + rank + 1)
    return fused


def rewrite_queries(query: str) -> list[str]:  # multi-query: original + rewrite into source vocabulary
    words = re.findall(r"[a-z0-9]+", query.lower())
    extra = [t for w in words for t in REWRITES.get(w, [])]
    queries = [query]
    if extra:
        queries.append(query + " " + " ".join(dict.fromkeys(extra)))
    if settings()["llm_rewrite"]:
        queries += _llm_rewrites(query)
    return list(dict.fromkeys(queries))


def _llm_rewrites(query: str) -> list[str]:  # optional LLM rewrite (counts toward the LLM budget of the caller)
    try:
        from .x6_hooks import new_usage
        from .x_llm import chat_json
        out, _ = chat_json("query_rewriter", new_usage(), {"query": query}, query=query)
        return [str(q) for q in out.get("queries", [])][:2]
    except Exception:
        return []


class _Reranker:
    def __init__(self):
        cfg = settings()
        try:
            from sentence_transformers import CrossEncoder
            self.model, self.name = CrossEncoder(cfg["reranker_model"]), cfg["reranker_model"]
        except Exception:
            if not cfg["allow_fallbacks"]:
                raise
            self.model, self.name = None, "overlap-fallback"

    def score(self, query: str, texts: list[str], prior: list[float]) -> list[float]:
        if self.model is not None:
            return [float(s) for s in self.model.predict([(query, t) for t in texts])]
        q = set(tokenize(query))  # fallback: share of query words covered, ties broken by the fused order
        top = max(prior) or 1.0
        return [len(q & set(tokenize(t))) / (len(q) or 1) + 0.5 * p / top for t, p in zip(texts, prior)]


@lru_cache(maxsize=1)
def _reranker() -> _Reranker:
    return _Reranker()


def search(query: str, top_k: int = 5, mode: str | None = None, rerank: bool | None = None,
           multi_query: bool | None = None) -> list[dict]:
    """Returns top_k passages: id, text, source, date, section, score, pipeline."""
    cfg = settings()
    mode = mode or cfg["mode"]
    rerank = cfg["rerank"] if rerank is None else rerank
    multi_query = cfg["multi_query"] if multi_query is None else multi_query
    passages = load_passages()
    queries = rewrite_queries(query) if multi_query else [query]
    rankings = []
    for q in queries:
        if mode in ("bm25", "hybrid"):
            s = bm25_scores(q)
            rankings.append([int(i) for i in np.argsort(-s) if s[i] > 0][: cfg["candidates"]])
        if mode in ("dense", "hybrid"):
            s = dense_scores(q)
            rankings.append([int(i) for i in np.argsort(-s)][: cfg["candidates"]])
    fused = rrf(rankings, cfg["rrf_k"])
    candidates = sorted(fused, key=fused.get, reverse=True)[: cfg["candidates"]]
    scores = {i: fused[i] for i in candidates}
    reranker_name = "none"
    if rerank and candidates:
        rr = _reranker()
        reranker_name = rr.name
        new = rr.score(query, [passages[i]["text"] for i in candidates], [fused[i] for i in candidates])
        scores = dict(zip(candidates, new))
        candidates = sorted(candidates, key=scores.get, reverse=True)
    embedder_name = _dense_index()[0].name if mode in ("dense", "hybrid") else "none"
    pipeline = {"mode": mode, "queries": len(queries), "embedder": embedder_name, "reranker": reranker_name}
    return [{**passages[i], "score": round(float(scores[i]), 5), "pipeline": pipeline} for i in candidates[:top_k]]


def get_passage(passage_id: str) -> dict | None:
    return next((p for p in load_passages() if p["id"] == passage_id), None)
