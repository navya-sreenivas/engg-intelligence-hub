"""Milestone 7: FastAPI service with API-key authentication."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.services.hub import Hub, HubError

app = FastAPI(title="Engineering Intelligence Hub", version="1.0.0")


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = os.getenv("HUB_API_KEY")
    if not expected:  # development mode: no key configured
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header")


def get_hub() -> Hub:
    return Hub()


class ScanRequest(BaseModel):
    repo_path: str | None = None
    repo_url: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=25)
    mode: str = Field(default="hybrid", pattern="^(hybrid|keyword|semantic)$")


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=6, ge=1, le=15)


class DebugRequest(BaseModel):
    traceback: str = Field(min_length=1)


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except HubError as exc:
        status = 409 if "No index" in str(exc) else 400
        raise HTTPException(status_code=status, detail=str(exc))


def _chunk_json(c) -> dict:
    return {"file": c.file_path, "kind": c.kind, "name": c.name, "start_line": c.start_line,
            "end_line": c.end_line, "text": c.text}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/scan", dependencies=[Depends(require_key)])
def scan(req: ScanRequest, hub: Hub = Depends(get_hub)):
    if req.repo_path:
        root = os.getenv("HUB_ALLOWED_ROOT")
        if root and not Path(req.repo_path).resolve().is_relative_to(Path(root).resolve()):
            raise HTTPException(status_code=403, detail="repo_path is outside HUB_ALLOWED_ROOT")
    return _run(hub.scan, repo_path=req.repo_path, repo_url=req.repo_url)


@app.post("/search", dependencies=[Depends(require_key)])
def search(req: SearchRequest, hub: Hub = Depends(get_hub)):
    results = _run(hub.search, req.query, req.top_k, req.mode)
    return {"results": [{"score": r["score"], **_chunk_json(r["chunk"])} for r in results]}


@app.post("/ask", dependencies=[Depends(require_key)])
def ask(req: AskRequest, hub: Hub = Depends(get_hub)):
    return _run(hub.ask, req.question, req.top_k)


@app.post("/debug", dependencies=[Depends(require_key)])
def debug(req: DebugRequest, hub: Hub = Depends(get_hub)):
    return _run(hub.debug, req.traceback)


@app.get("/architecture", dependencies=[Depends(require_key)])
def architecture(hub: Hub = Depends(get_hub)):
    g = _run(hub.graph)
    return {"summary": g.summary(), "mermaid": g.to_mermaid()}


@app.get("/architecture/module", dependencies=[Depends(require_key)])
def architecture_module(name: str, hub: Hub = Depends(get_hub)):
    return _run(hub.explain_module, name)


@app.get("/commits", dependencies=[Depends(require_key)])
def commits(n: int = 10, hub: Hub = Depends(get_hub)):
    return {"commits": _run(hub.commits, min(max(n, 1), 50))}


@app.get("/commits/{sha}/impact", dependencies=[Depends(require_key)])
def commit_impact(sha: str, hub: Hub = Depends(get_hub)):
    return _run(hub.commit_impact, sha)
