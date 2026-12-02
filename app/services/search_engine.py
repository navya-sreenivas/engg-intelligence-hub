"""Keyword search (BM25) with code-aware tokenization."""
from __future__ import annotations

import math
import re
from collections import Counter

STOPWORDS = {"the", "a", "an", "is", "are", "was", "of", "in", "on", "to", "and", "or", "for",
             "how", "what", "where", "which", "does", "do", "this", "that", "it", "with", "me",
             "show", "find", "from", "by", "be", "can", "my", "our", "its", "def", "self", "return",
             "import", "if", "else", "not", "none", "true", "false", "who", "why", "when", "used"}

SYNONYMS = {
    "multiplication": ["multiply", "product", "times"], "multiply": ["product", "multiplication"],
    "product": ["multiply"], "addition": ["add", "sum", "plus"], "add": ["sum", "addition"],
    "sum": ["add", "total"], "subtraction": ["subtract", "minus"], "division": ["divide"],
    "total": ["sum", "amount", "calculate"], "cost": ["price", "amount", "total", "charge"],
    "price": ["cost", "amount"], "bill": ["invoice", "amount"], "billing": ["invoice", "amount"],
    "calculation": ["calculate", "compute"], "compute": ["calculate"],
    "login": ["authenticate", "auth", "signin"], "authentication": ["login", "auth", "token"],
    "delete": ["remove", "drop"], "remove": ["delete"], "create": ["add", "new", "insert"],
    "fetch": ["get", "load", "retrieve", "read"], "save": ["write", "store", "persist"],
    "error": ["exception", "raise", "fail"], "database": ["db", "sql", "sqlite", "connection"],
    "config": ["settings", "configuration"], "configuration": ["config", "settings"],
    "entry": ["main"], "start": ["main", "run"],
}

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PART = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def stem(w: str) -> str:
    if len(w) <= 3:
        return w
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("ing") and len(w) > 5:
        w = w[:-3]
    elif w.endswith("ed") and len(w) > 4:
        w = w[:-2]
    elif w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if w.endswith("e") and len(w) > 4:
        w = w[:-1]
    return w


def tokenize(text: str, expand: bool = False) -> list:
    """Split identifiers (snake_case, camelCase) into stemmed lowercase tokens."""
    out = []
    for word in _WORD.findall(text):
        parts = [p.lower() for p in _PART.findall(word.replace("_", " "))]
        tokens = parts + ([word.lower()] if len(parts) > 1 else [])
        for t in tokens:
            if len(t) < 2 or t in STOPWORDS:
                continue
            out.append(stem(t))
            if expand:
                out.extend(stem(s) for s in SYNONYMS.get(t, []))
    return out


def doc_tokens(chunk) -> list:
    return (tokenize(chunk.text) + tokenize(chunk.name) * 3 + tokenize(chunk.file_path)
            + tokenize(chunk.docstring))


class BM25Index:
    def __init__(self, chunks, k1: float = 1.5, b: float = 0.75):
        self.chunks, self.k1, self.b = chunks, k1, b
        self.docs = [Counter(doc_tokens(c)) for c in chunks]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avgdl = (sum(self.lengths) / len(self.lengths)) if self.lengths else 1.0
        self.df = Counter()
        for d in self.docs:
            self.df.update(d.keys())

    def search(self, query: str, top_k: int = 5) -> list:
        """Returns [(chunk_index, score)] sorted by score."""
        n = len(self.chunks)
        q_tokens = set(tokenize(query, expand=True))
        scores = []
        for i, doc in enumerate(self.docs):
            score = 0.0
            for t in q_tokens:
                tf = doc.get(t, 0)
                if not tf:
                    continue
                idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                norm = tf + self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avgdl)
                score += idf * tf * (self.k1 + 1) / norm
            if score > 0:
                scores.append((i, score))
        scores.sort(key=lambda x: -x[1])
        return scores[:top_k]
