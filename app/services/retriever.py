"""Hybrid retriever: BM25 + vector similarity fused with Reciprocal Rank Fusion."""
from __future__ import annotations

from app.services.search_engine import BM25Index, tokenize

RRF_K = 60
MIN_VECTOR_SIM = 0.08
KIND_WEIGHT = {"function": 1.0, "method": 1.0, "class": 0.95, "module": 0.8, "text": 0.8}


class Retriever:
    def __init__(self, chunks, embedder, store):
        self.chunks, self.embedder, self.store = chunks, embedder, store
        self.bm25 = BM25Index(chunks)

    def search(self, query: str, top_k: int = 5, mode: str = "hybrid") -> list:
        pool = max(top_k * 4, 20)
        fused: dict = {}
        if mode in ("hybrid", "keyword"):
            for rank, (i, _) in enumerate(self.bm25.search(query, pool)):
                fused[i] = fused.get(i, 0.0) + 1 / (RRF_K + rank + 1)
        if mode in ("hybrid", "semantic") and self.store is not None:
            hits = self.store.search(self.embedder.embed_query(query), pool)
            for rank, (i, sim) in enumerate(h for h in hits if h[1] >= MIN_VECTOR_SIM):
                fused[i] = fused.get(i, 0.0) + 1 / (RRF_K + rank + 1)
        for i in fused:
            fused[i] *= KIND_WEIGHT.get(self.chunks[i].kind, 0.8)
        # definitions whose name matches a query word are what users usually want
        q_tokens = set(tokenize(query, expand=True))
        for i in fused:
            if q_tokens & set(tokenize(self.chunks[i].name)):
                fused[i] *= 1.25
        ranked = sorted(fused.items(), key=lambda x: -x[1])[:top_k]
        return [{"score": round(score * 100, 2), "chunk": self.chunks[i]} for i, score in ranked]
