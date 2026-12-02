"""Facade that wires every service together. CLI and API both use this."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from app.services import architecture, assistant, debugger, github_service
from app.services.embeddings import embedding_text, get_embedder
from app.services.llm import LLM
from app.services.repo_scanner import read_jsonl, scan_repository, write_jsonl
from app.services.retriever import Retriever
from app.services.vector_store import VectorStore


class HubError(Exception):
    """A user-facing error (bad input, missing index...)."""


def data_dir() -> Path:
    return Path(os.getenv("HUB_DATA_DIR", "data"))


def default_index_path() -> Path:
    return data_dir() / "indexed_repo.jsonl"


class Hub:
    def __init__(self, index_path=None, llm=None, embedder=None):
        self.index_path = Path(index_path) if index_path else default_index_path()
        self.meta_path = self.index_path.with_suffix(".meta.json")
        self.vectors_path = self.index_path.with_suffix(".vectors.npz")
        self.llm = llm if llm is not None else LLM()
        self._embedder = embedder
        self._chunks = None
        self._retriever = None

    # ---- Milestone 1 + 2: scan & index ------------------------------------------------
    @property
    def embedder(self):
        if self._embedder is None:
            self._embedder = get_embedder()
        return self._embedder

    def scan(self, repo_path=None, repo_url=None) -> dict:
        if not repo_path and not repo_url:
            raise HubError("Provide a repo path or a GitHub URL.")
        try:
            if repo_url:
                repo_path = github_service.clone_repo(repo_url, data_dir() / "repos")
            chunks, stats = scan_repository(repo_path)
        except (FileNotFoundError, github_service.GitError) as exc:
            raise HubError(str(exc)) from exc
        write_jsonl(chunks, self.index_path)
        vectors = self.embedder.embed([embedding_text(c) for c in chunks])
        VectorStore(vectors, self.embedder.name).save(self.vectors_path)
        stats.update({"embedding_provider": self.embedder.name, "index_path": str(self.index_path),
                      "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        self.meta_path.write_text(json.dumps(stats, indent=2), encoding="utf-8")
        self._chunks = self._retriever = None
        return stats

    def meta(self) -> dict:
        return json.loads(self.meta_path.read_text(encoding="utf-8")) if self.meta_path.exists() else {}

    def chunks(self) -> list:
        if self._chunks is None:
            if not self.index_path.exists():
                raise HubError(f"No index found at {self.index_path}. Run: python -m app.cli scan --repo-path <path>")
            self._chunks = read_jsonl(self.index_path)
        return self._chunks

    def retriever(self) -> Retriever:
        if self._retriever is None:
            chunks = self.chunks()
            store = None
            if self.vectors_path.exists():
                loaded = VectorStore.load(self.vectors_path)
                if len(loaded.matrix) == len(chunks) and loaded.provider == self.embedder.name:
                    store = loaded
            if store is None:
                store = VectorStore(self.embedder.embed([embedding_text(c) for c in chunks]), self.embedder.name)
            self._retriever = Retriever(chunks, self.embedder, store)
        return self._retriever

    def search(self, query: str, top_k: int = 5, mode: str = "hybrid") -> list:
        return self.retriever().search(query, top_k=top_k, mode=mode)

    # ---- Milestone 3: assistant -------------------------------------------------------
    def ask(self, question: str, top_k: int = 6) -> dict:
        return assistant.answer_question(question, self.retriever(), self.llm, top_k=top_k)

    # ---- Milestone 4: debugging -------------------------------------------------------
    def debug(self, traceback_text: str, use_llm: bool = True) -> dict:
        try:
            report = debugger.analyze_traceback(traceback_text, self.chunks(), self.retriever())
        except ValueError as exc:
            raise HubError(str(exc)) from exc
        if use_llm and self.llm.available:
            try:
                report["ai_explanation"] = debugger.ai_explain(report, self.llm)
            except Exception as exc:
                report["ai_explanation"] = f"(LLM call failed: {type(exc).__name__})"
        return report

    # ---- Milestone 5: architecture ----------------------------------------------------
    def graph(self) -> architecture.DependencyGraph:
        return architecture.DependencyGraph(self.chunks())

    def explain_module(self, name: str) -> dict:
        try:
            info = self.graph().explain(name)
        except KeyError as exc:
            raise HubError(exc.args[0]) from exc
        if self.llm.available:
            try:
                info["ai_explanation"] = self.llm.complete(
                    "You explain software modules to new engineers. Be concise.",
                    f"Explain the purpose of this module and how it relates to others:\n{json.dumps(info, indent=2)}",
                    max_tokens=600)
            except Exception:
                pass
        return info

    # ---- Milestone 6: GitHub ----------------------------------------------------------
    def _repo(self) -> Path:
        path = Path(self.meta().get("repo_path", ""))
        if not path.is_dir() or not (path / ".git").exists():
            raise HubError("The scanned repository is not a git checkout. Scan a git repo or use --repo-url.")
        return path

    def commits(self, n: int = 10) -> list:
        try:
            return github_service.recent_commits(self._repo(), n)
        except github_service.GitError as exc:
            raise HubError(str(exc)) from exc

    def commit_impact(self, sha: str = "HEAD") -> dict:
        try:
            result = github_service.analyze_commit(self._repo(), sha, self.chunks(), self.graph())
        except github_service.GitError as exc:
            raise HubError(str(exc)) from exc
        if self.llm.available:
            try:
                result["ai_summary"] = self.llm.complete(
                    "You review git commits. Summarise intent, risk and what to test. Be concise.",
                    json.dumps(result, indent=2), max_tokens=500)
            except Exception:
                pass
        return result
