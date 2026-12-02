"""Splits documentation and non-Python text files into overlapping line windows."""
from __future__ import annotations

from pathlib import Path

from app.services.code_parser import CodeChunk


def chunk_text(text: str, file_path: str, max_lines: int = 40, overlap: int = 5) -> list:
    lines = text.splitlines()
    chunks, start = [], 0
    step = max(1, max_lines - overlap)
    while start < len(lines):
        window = lines[start:start + max_lines]
        body = "\n".join(window).strip()
        if body:
            chunks.append(CodeChunk(
                kind="text", name=Path(file_path).name, file_path=file_path,
                start_line=start + 1, end_line=start + len(window), text=body,
            ))
        if start + max_lines >= len(lines):
            break
        start += step
    return chunks
