"""Python code parser: turns source files into structured chunks using the AST."""
from __future__ import annotations

import ast
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

MAX_CHUNK_LINES = 300


@dataclass
class CodeChunk:
    kind: str  # module | class | function | method | text
    name: str
    file_path: str
    start_line: int
    end_line: int
    text: str
    imports: list = field(default_factory=list)
    imported_names: list = field(default_factory=list)  # module chunks only
    calls: list = field(default_factory=list)
    docstring: str = ""
    parent: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "CodeChunk":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


def _call_name(node: ast.Call):
    func, parts = node.func, []
    while isinstance(func, ast.Attribute):
        parts.append(func.attr)
        func = func.value
    if isinstance(func, ast.Name):
        parts.append(func.id)
        return ".".join(reversed(parts))
    return parts[0] if parts else None


def _collect_calls(node) -> list:
    calls = []
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            name = _call_name(n)
            if name and name not in calls:
                calls.append(name)
    return calls


def _join(base: str, name: str) -> str:
    return base + name if base.endswith(".") else f"{base}.{name}"


def _collect_imports(tree) -> tuple[list, list]:
    imports, names = [], []

    def add(lst, value):
        if value and value not in lst:
            lst.append(value)

    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                add(imports, a.name)
        elif isinstance(n, ast.ImportFrom):
            base = "." * n.level + (n.module or "")
            if n.module:
                add(imports, base)
            for a in n.names:
                if a.name != "*" and base:
                    add(names, _join(base, a.name))
    return imports, names


def _slice(lines: list, start: int, end: int, limit: int = MAX_CHUNK_LINES) -> str:
    end_cut = min(end, start + limit - 1)
    return "\n".join(lines[start - 1:end_cut])


def _start(node) -> int:
    decorators = getattr(node, "decorator_list", [])
    return min([node.lineno] + [d.lineno for d in decorators])


def parse_python_source(source: str, file_path: str) -> list:
    tree = ast.parse(source)
    lines = source.splitlines()
    imports, imported_names = _collect_imports(tree)
    chunks = []

    head_end = max(1, min(len(lines), 40))
    chunks.append(CodeChunk(
        kind="module", name=Path(file_path).name, file_path=file_path,
        start_line=1, end_line=head_end, text="\n".join(lines[:head_end]),
        imports=imports, imported_names=imported_names,
        docstring=(ast.get_docstring(tree) or "").strip(),
    ))

    def add_function(node, parent=""):
        start, end = _start(node), node.end_lineno
        chunks.append(CodeChunk(
            kind="method" if parent else "function",
            name=f"{parent}.{node.name}" if parent else node.name,
            file_path=file_path, start_line=start, end_line=end,
            text=_slice(lines, start, end), imports=imports,
            calls=_collect_calls(node),
            docstring=(ast.get_docstring(node) or "").strip(), parent=parent,
        ))

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add_function(node)
        elif isinstance(node, ast.ClassDef):
            start, end = _start(node), node.end_lineno
            chunks.append(CodeChunk(
                kind="class", name=node.name, file_path=file_path,
                start_line=start, end_line=end,
                text=_slice(lines, start, end, limit=60), imports=imports,
                docstring=(ast.get_docstring(node) or "").strip(),
            ))
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    add_function(sub, parent=node.name)
    return chunks


def parse_python_file(path, relative_path: str | None = None) -> list:
    path = Path(path)
    source = path.read_text(encoding="utf-8", errors="replace")
    return parse_python_source(source, relative_path or path.name)
