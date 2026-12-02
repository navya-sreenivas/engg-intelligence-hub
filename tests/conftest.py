import shutil
import subprocess
from pathlib import Path

import pytest

from app.services.hub import Hub

SAMPLE = Path(__file__).resolve().parent.parent / "sample_repo"


@pytest.fixture()
def hub(tmp_path):
    class NoLLM:
        available = False
    h = Hub(tmp_path / "idx.jsonl", llm=NoLLM())
    h.scan(repo_path=SAMPLE)
    return h


@pytest.fixture()
def git_repo(tmp_path):
    """A git copy of sample_repo with two commits."""
    repo = tmp_path / "repo"
    shutil.copytree(SAMPLE, repo)

    def git(*a):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@t", *a], cwd=repo, check=True,
                       capture_output=True)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "initial")
    calc = repo / "calculator.py"
    calc.write_text(calc.read_text().replace("return a * b", "return a * b  # changed"))
    git("commit", "-qam", "tweak multiply")
    return repo
