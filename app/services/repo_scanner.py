"""Walks a repository, skips junk/secrets, and turns files into chunks."""
from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

from app.services.chunker import chunk_text
from app.services.code_parser import CodeChunk, parse_python_file

SKIP_DIRS = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".pytest_cache",
             ".mypy_cache", ".idea", ".vscode", "dist", "build", ".tox", ".eggs", "site-packages"}
TEXT_EXTS = {".md", ".txt", ".rst", ".json", ".yaml", ".yml", ".toml", ".cfg", ".ini",
             ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".c", ".h", ".cpp", ".cs",
             ".rb", ".php", ".sh", ".sql", ".html", ".css", ".ps1"}
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".crt"}
MAX_FILE_BYTES = 1_000_000


def is_secret(name: str) -> bool:
    lower = name.lower()
    if lower.startswith(".env") and not lower.endswith((".example", ".sample")):
        return True
    return (Path(lower).suffix in SECRET_SUFFIXES or lower.startswith("id_rsa")
            or "secret" in lower or lower in {"credentials.json", ".npmrc", ".pypirc"})


def scan_repository(repo_path) -> tuple[list, dict]:
    root = Path(repo_path).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Repository path not found: {root}")
    chunks, languages, files, skipped = [], Counter(), 0, 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for filename in sorted(filenames):
            full = Path(dirpath) / filename
            rel = full.relative_to(root).as_posix()
            suffix = full.suffix.lower()
            if is_secret(filename) or (suffix != ".py" and suffix not in TEXT_EXTS):
                skipped += 1
                continue
            try:
                if full.stat().st_size > MAX_FILE_BYTES:
                    skipped += 1
                    continue
                if suffix == ".py":
                    try:
                        new = parse_python_file(full, rel)
                    except (SyntaxError, ValueError):
                        new = chunk_text(full.read_text(encoding="utf-8", errors="replace"), rel)
                else:
                    new = chunk_text(full.read_text(encoding="utf-8", errors="replace"), rel)
            except OSError:
                skipped += 1
                continue
            files += 1
            languages[suffix or "other"] += 1
            chunks.extend(new)
    stats = {"repo_path": str(root), "repo_name": root.name, "files": files,
             "skipped": skipped, "chunks": len(chunks), "languages": dict(languages)}
    return chunks, stats


def write_jsonl(chunks, path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")


def read_jsonl(path) -> list:
    with Path(path).open("r", encoding="utf-8") as f:
        return [CodeChunk.from_dict(json.loads(line)) for line in f if line.strip()]
