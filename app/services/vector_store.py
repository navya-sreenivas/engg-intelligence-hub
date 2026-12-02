"""Tiny numpy vector store with cosine similarity, persisted as .npz."""
from __future__ import annotations

from pathlib import Path

import numpy as np


class VectorStore:
    def __init__(self, matrix: np.ndarray, provider: str):
        self.matrix, self.provider = matrix, provider

    def save(self, path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, matrix=self.matrix, provider=np.array(self.provider))

    @classmethod
    def load(cls, path) -> "VectorStore":
        data = np.load(path, allow_pickle=False)
        return cls(data["matrix"], str(data["provider"]))

    def search(self, query_vec: np.ndarray, top_k: int = 10) -> list:
        if not len(self.matrix):
            return []
        sims = self.matrix @ query_vec
        order = np.argsort(-sims)[:top_k]
        return [(int(i), float(sims[i])) for i in order]
