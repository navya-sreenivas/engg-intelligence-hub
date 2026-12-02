"""Embedding providers. Default is local and dependency-free; sentence-transformers is optional."""
from __future__ import annotations

import math
import os
import zlib
from collections import Counter

import numpy as np

from app.services.search_engine import tokenize


def embedding_text(chunk) -> str:
    return f"{chunk.kind} {chunk.name} {chunk.file_path} {chunk.docstring}\n{chunk.text}"


class HashingEmbedder:
    """Signed feature-hashing of identifier-aware tokens, bigrams and char trigrams."""
    name = "hashing"

    def __init__(self, dim: int = 768):
        self.dim = dim

    def _vector(self, tokens: list) -> np.ndarray:
        feats = Counter(tokens)
        feats.update(f"{a}_{b}" for a, b in zip(tokens, tokens[1:]))
        vec = np.zeros(self.dim, dtype=np.float32)
        for f, count in feats.items():
            h = zlib.crc32(f.encode())
            sign = 1.0 if zlib.adler32(f.encode()) & 1 else -1.0
            vec[h % self.dim] += sign * (1 + math.log(count))
        for t in set(tokens):
            if len(t) >= 5:
                for i in range(len(t) - 2):
                    g = ("#" + t[i:i + 3]).encode()
                    vec[zlib.crc32(g) % self.dim] += 0.3 * (1.0 if zlib.adler32(g) & 1 else -1.0)
        norm = np.linalg.norm(vec)
        return vec / norm if norm else vec

    def embed(self, texts: list) -> np.ndarray:
        return np.vstack([self._vector(tokenize(t)) for t in texts]) if texts else np.zeros((0, self.dim), np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        return self._vector(tokenize(query, expand=True))


class SentenceTransformerEmbedder:
    """True neural embeddings. Needs: pip install sentence-transformers"""
    name = "sentence-transformers"

    def __init__(self, model: str | None = None):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("Run: pip install -r requirements-ml.txt") from exc
        self.model = SentenceTransformer(model or os.getenv(
            "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"))

    def embed(self, texts: list) -> np.ndarray:  # pragma: no cover
        return np.asarray(self.model.encode(texts, normalize_embeddings=True, batch_size=32), dtype=np.float32)

    def embed_query(self, query: str) -> np.ndarray:  # pragma: no cover
        return self.embed([query])[0]


def get_embedder(provider: str | None = None):
    provider = (provider or os.getenv("EMBEDDING_PROVIDER", "hashing")).lower()
    if provider in ("sentence-transformers", "st"):
        return SentenceTransformerEmbedder()
    return HashingEmbedder()
