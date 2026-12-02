"""Milestone 4: analyse Python tracebacks against the indexed repository."""
from __future__ import annotations

import re

FRAME_RE = re.compile(r'File "(?P<file>[^"]+)", line (?P<line>\d+), in (?P<func>[^\n]+)')
EXC_LINE = re.compile(r"^([A-Za-z_][\w.]*)(?::\s?(.*))?$")

HINTS = {
    "ZeroDivisionError": ["A divisor is 0. Guard the division (e.g. `if not values:`) or validate inputs earlier."],
    "KeyError": ["A dict key is missing. Use `.get()` with a default or check the key exists; inspect where the dict is built."],
    "IndexError": ["An index is out of range. The list is shorter than expected, possibly empty."],
    "AttributeError": ["The object does not have that attribute. Check its type; a function may be returning None or a different type."],
    "TypeError": ["Wrong type or wrong arguments. Check the call signature and the types of the values passed in."],
    "ValueError": ["The value has the right type but is unacceptable (parsing, unpacking, range). Validate input before use."],
    "NameError": ["A name is used before it is defined or is misspelled. Check imports and variable names."],
    "UnboundLocalError": ["A local variable is read before assignment; it may be assigned only in one branch."],
    "FileNotFoundError": ["The path does not exist relative to the current working directory. Print `os.getcwd()` and use absolute paths."],
    "PermissionError": ["The process lacks permission, or the path is a directory/locked file (common on Windows)."],
    "RecursionError": ["A function calls itself without a reachable base case."],
    "AssertionError": ["An assert failed. Compare the actual and expected values in the failing line."],
    "UnicodeDecodeError": ["The file encoding is not what was assumed. Open with `encoding='utf-8'` or the right codec."],
    "JSONDecodeError": ["The text is not valid JSON (empty response, trailing comma, or HTML error page)."],
    "ConnectionError": ["The network call failed. Check URL, connectivity, proxies and timeouts."],
    "TimeoutError": ["An operation took too long. Add retries/timeouts and check the remote service."],
}


def parse_traceback(text: str):
    frames = [{"file": m["file"], "line": int(m["line"]), "function": m["func"].strip()}
              for m in FRAME_RE.finditer(text)]
    exc_type, exc_msg = None, ""
    for line in reversed(text.strip().splitlines()):
        s = line.rstrip()
        if not s or s[0].isspace() or s.startswith(("Traceback", "During handling", "The above exception", "^")):
            continue
        m = EXC_LINE.match(s)
        if m:
            exc_type, exc_msg = m.group(1), (m.group(2) or "").strip()
            break
    return exc_type, exc_msg, frames


def _norm(p: str) -> str:
    return p.replace("\\", "/").lower()


def _match_repo_file(frame_file: str, repo_files: set):
    fp, best = _norm(frame_file), None
    for f in repo_files:
        nf = _norm(f)
        if (fp == nf or fp.endswith("/" + nf)) and (best is None or len(nf) > len(_norm(best))):
            best = f
    return best


def _enclosing(chunks, file_path: str, line: int):
    cands = [c for c in chunks if c.file_path == file_path and c.kind in ("function", "method", "class")
             and c.start_line <= line <= c.end_line]
    if cands:
        return min(cands, key=lambda c: c.end_line - c.start_line)
    mods = [c for c in chunks if c.file_path == file_path and c.kind == "module"]
    return mods[0] if mods and mods[0].start_line <= line <= mods[0].end_line else None


def _context(chunk, line: int, radius: int = 3) -> list:
    if chunk is None:
        return []
    out = []
    for i, text in enumerate(chunk.text.splitlines()):
        n = chunk.start_line + i
        if line - radius <= n <= line + radius:
            out.append({"line": n, "text": text, "error": n == line})
    return out


def _message_hints(msg: str, chunks) -> list:
    hints = []
    if "NoneType" in msg:
        hints.append("A value is None. Find the function that produced it - it may be missing a `return` or hit an empty branch.")
    m = re.search(r"No module named '([\w.]+)'", msg)
    if m:
        name = m.group(1)
        internal = any(c.file_path.replace("/", ".").removesuffix(".py").endswith(name) for c in chunks if c.kind == "module")
        hints.append(f"'{name}' is an internal module: run from the project root (e.g. `python -m app.cli ...`) and check the import path."
                     if internal else f"'{name}' is not installed in this environment: activate the venv and `pip install {name.split('.')[0]}`.")
    m = re.search(r"(\w+)\(\) (?:takes|got|missing)", msg)
    if m:
        fn = next((c for c in chunks if c.kind in ("function", "method") and c.name.split(".")[-1] == m.group(1)), None)
        if fn:
            hints.append(f"Signature of `{fn.name}`: `{fn.text.splitlines()[0].strip()}` ({fn.file_path}:{fn.start_line}). Compare it with the call site.")
    return hints


def analyze_traceback(text: str, chunks, retriever=None) -> dict:
    exc_type, exc_msg, raw_frames = parse_traceback(text)
    if not raw_frames and not exc_type:
        raise ValueError("No Python traceback found in the text provided.")
    repo_files = {c.file_path for c in chunks}
    frames = []
    for fr in raw_frames:
        rel = _match_repo_file(fr["file"], repo_files)
        chunk = _enclosing(chunks, rel, fr["line"]) if rel else None
        frames.append({**fr, "repo_file": rel, "in_repo": rel is not None,
                       "chunk": ({"name": chunk.name, "kind": chunk.kind, "start_line": chunk.start_line,
                                  "end_line": chunk.end_line} if chunk else None),
                       "code_context": _context(chunk, fr["line"])})
    in_repo = [f for f in frames if f["in_repo"]]
    culprit = in_repo[-1] if in_repo else None

    callers = []
    if culprit and culprit["chunk"] and culprit["chunk"]["kind"] != "module":
        short = culprit["chunk"]["name"].split(".")[-1]
        for c in chunks:
            if c.kind in ("function", "method", "module") and any(
                    x == short or x.endswith("." + short) for x in c.calls):
                callers.append({"name": c.name, "file": c.file_path, "start_line": c.start_line, "end_line": c.end_line})
    related = []
    if retriever is not None:
        seen = {(f["repo_file"], f["chunk"]["name"]) for f in in_repo if f["chunk"]}
        query = " ".join(filter(None, [culprit["chunk"]["name"] if culprit and culprit["chunk"] else "", exc_msg]))
        for r in retriever.search(query, top_k=4):
            c = r["chunk"]
            if (c.file_path, c.name) not in seen and c.kind != "text":
                related.append({"name": c.name, "file": c.file_path, "start_line": c.start_line, "end_line": c.end_line})
    short_type = (exc_type or "").split(".")[-1]
    hints = HINTS.get(short_type, []) + _message_hints(exc_msg, chunks)
    return {"exception": {"type": exc_type, "message": exc_msg}, "frames": frames, "culprit": culprit,
            "callers": callers[:5], "related": related[:3], "hints": hints}


def format_report(report: dict) -> str:
    e = report["exception"]
    out = [f"Exception: {e['type']}: {e['message']}", "", "Call chain (oldest -> newest):"]
    for f in report["frames"]:
        where = f"{f['repo_file']}:{f['line']}" if f["in_repo"] else f"{f['file']}:{f['line']} (outside repo)"
        out.append(f"  - {where} in {f['function']}")
    c = report["culprit"]
    if c:
        out += ["", f"Most likely culprit: {c['repo_file']}:{c['line']} in {c['function']}"]
        for row in c["code_context"]:
            out.append(f"  {'>>' if row['error'] else '  '} {row['line']:>4} | {row['text']}")
    if report["callers"]:
        out += ["", "Called from:"] + [f"  - {x['name']} ({x['file']}:{x['start_line']}-{x['end_line']})" for x in report["callers"]]
    if report["hints"]:
        out += ["", "Likely causes / what to check:"] + [f"  - {h}" for h in report["hints"]]
    if report["related"]:
        out += ["", "Related code worth a look:"] + [f"  - {x['name']} ({x['file']}:{x['start_line']}-{x['end_line']})" for x in report["related"]]
    if report.get("ai_explanation"):
        out += ["", "AI explanation:", report["ai_explanation"]]
    return "\n".join(out)


DEBUG_SYSTEM = ("You are a senior engineer debugging a Python project. Using only the traceback and code shown, "
                "explain the root cause, then give a concrete fix with a code snippet. Cite [path:line]. Be concise.")


def ai_explain(report: dict, llm) -> str:
    c = report["culprit"]
    code = "\n".join(f"{r['line']}: {r['text']}" for r in c["code_context"]) if c else "(no repository frame)"
    prompt = (f"{format_report(report)}\n\nCode around the failing line:\n{code}\n\n"
              "What is the root cause and how do I fix it?")
    return llm.complete(DEBUG_SYSTEM, prompt)
