import shutil

import pytest

from app.services.github_service import GitError, clone_repo
from app.services.hub import Hub

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def test_commit_impact_maps_changes_to_functions(tmp_path, git_repo):
    hub = Hub(tmp_path / "idx.jsonl", llm=type("L", (), {"available": False})())
    hub.scan(repo_path=git_repo)
    commits = hub.commits(5)
    assert [c["subject"] for c in commits] == ["tweak multiply", "initial"]
    impact = hub.commit_impact("HEAD")
    assert [f["name"] for f in impact["functions_affected"]] == ["multiply"]
    assert set(impact["impacted_modules"]) == {"billing", "main"}
    assert impact["risk"] in {"low", "medium"}


def test_clone_rejects_non_github_urls(tmp_path):
    for bad in ["file:///etc/passwd", "https://evil.com/a/b", "--upload-pack=x", "https://github.com/a/b;rm"]:
        with pytest.raises(GitError):
            clone_repo(bad, tmp_path)
