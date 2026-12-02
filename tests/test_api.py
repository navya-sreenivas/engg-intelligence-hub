from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import app

SAMPLE = str(Path(__file__).resolve().parent.parent / "sample_repo")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("HUB_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("HUB_API_KEY", "secret-key")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return TestClient(app)


H = {"X-API-Key": "secret-key"}


def test_auth_required(client):
    assert client.get("/health").status_code == 200
    assert client.post("/search", json={"query": "x"}).status_code == 401
    assert client.post("/search", json={"query": "x"}, headers={"X-API-Key": "bad"}).status_code == 401


def test_full_flow(client):
    assert client.post("/search", json={"query": "multiply"}, headers=H).status_code == 409  # no index yet
    assert client.post("/scan", json={"repo_path": SAMPLE}, headers=H).json()["chunks"] > 5
    hits = client.post("/search", json={"query": "multiplication"}, headers=H).json()["results"]
    assert hits[0]["name"] == "multiply"
    assert "sources" in client.post("/ask", json={"question": "Where is add defined?"}, headers=H).json()
    tb = 'File "x/buggy.py", line 5, in average\n    r\nZeroDivisionError: division by zero'
    assert client.post("/debug", json={"traceback": tb}, headers=H).json()["culprit"]["repo_file"] == "buggy.py"
    assert "graph LR" in client.get("/architecture", headers=H).json()["mermaid"]
    assert client.get("/architecture/module", params={"name": "billing"}, headers=H).json()["imports"] == ["calculator"]
    assert client.post("/scan", json={}, headers=H).status_code == 400


def test_allowed_root_enforced(client, monkeypatch, tmp_path):
    monkeypatch.setenv("HUB_ALLOWED_ROOT", str(tmp_path))
    assert client.post("/scan", json={"repo_path": SAMPLE}, headers=H).status_code == 403
