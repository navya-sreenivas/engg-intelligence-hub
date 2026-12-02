"""Milestone 3: RAG assistant that answers with file and line references."""
from __future__ import annotations

SYSTEM = (
    "You are Engineering Intelligence Hub, an assistant that answers questions about one specific "
    "codebase. Use ONLY the code context provided. Cite every claim with a reference in the form "
    "[path:start-end]. If the context is not enough, say what is missing instead of guessing. "
    "Be concise and precise."
)


def ref(chunk) -> str:
    return f"{chunk.file_path}:{chunk.start_line}-{chunk.end_line}"


def build_context(results: list, max_chars: int = 14000) -> str:
    parts, used = [], 0
    for r in results:
        c = r["chunk"]
        block = f"### {ref(c)} ({c.kind} {c.name})\n{c.text}\n"
        if used + len(block) > max_chars:
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


def sources_of(results: list) -> list:
    return [{"file": r["chunk"].file_path, "start_line": r["chunk"].start_line,
             "end_line": r["chunk"].end_line, "kind": r["chunk"].kind,
             "name": r["chunk"].name, "score": r["score"]} for r in results]


def extractive_answer(question: str, results: list) -> str:
    if not results:
        return "I could not find relevant code for that question in the indexed repository."
    lines = ["Most relevant code (retrieval-only mode, no LLM key configured):"]
    for i, r in enumerate(results[:3], 1):
        c = r["chunk"]
        summary = c.docstring.splitlines()[0] if c.docstring else ""
        lines.append(f"{i}. [{ref(c)}] {c.kind} `{c.name}`" + (f" - {summary}" if summary else ""))
    return "\n".join(lines)


def answer_question(question: str, retriever, llm=None, top_k: int = 6) -> dict:
    results = retriever.search(question, top_k=top_k)
    if not results:
        return {"answer": extractive_answer(question, results), "sources": [], "mode": "retrieval-only"}
    if llm is not None and llm.available:
        try:
            prompt = f"Question: {question}\n\nCode context:\n{build_context(results)}"
            return {"answer": llm.complete(SYSTEM, prompt), "sources": sources_of(results), "mode": "llm"}
        except Exception as exc:  # network/auth errors should not break the tool
            note = f"\n\n(LLM call failed: {type(exc).__name__}. Showing retrieval results instead.)"
            return {"answer": extractive_answer(question, results) + note,
                    "sources": sources_of(results), "mode": "retrieval-only"}
    return {"answer": extractive_answer(question, results), "sources": sources_of(results),
            "mode": "retrieval-only"}
