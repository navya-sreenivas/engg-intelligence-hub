"""Milestone 5: module dependency graph, cycles, and module explanations."""
from __future__ import annotations

import sys
from collections import Counter, defaultdict

STDLIB = set(getattr(sys, "stdlib_module_names", ()))


def module_name_for(path: str) -> str:
    p = path[:-3] if path.endswith(".py") else path
    parts = p.split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


class DependencyGraph:
    def __init__(self, chunks):
        self.files: dict = {}
        self.chunks = chunks
        mods = [c for c in chunks if c.kind == "module" and c.file_path.endswith(".py")]
        for c in mods:
            self.files[module_name_for(c.file_path)] = c.file_path
        self.edges = defaultdict(set)
        self.external = defaultdict(set)
        for c in mods:
            me = module_name_for(c.file_path)
            is_pkg = c.file_path.endswith("__init__.py")
            package = me if is_pkg else me.rpartition(".")[0]
            self.edges.setdefault(me, set())
            for name in list(c.imports) + list(c.imported_names):
                target = self._resolve(name, package)
                if target and target != me:
                    self.edges[me].add(target)
                elif target is None and not name.startswith("."):
                    top = name.split(".")[0]
                    if top not in {m.split(".")[0] for m in self.files} and name in c.imports:
                        self.external[me].add(top)

    def _resolve(self, name: str, package: str):
        if name.startswith("."):
            level = len(name) - len(name.lstrip("."))
            rest = name[level:]
            base = package.split(".") if package else []
            base = base[:max(0, len(base) - (level - 1))]
            name = ".".join(base + ([rest] if rest else []))
            if not name:
                return None
        parts = name.split(".")
        for i in range(len(parts), 0, -1):
            m = ".".join(parts[:i])
            if m in self.files:
                return m
        for i in range(len(parts), 0, -1):
            m = ".".join(parts[:i])
            matches = [x for x in self.files if x.endswith("." + m)]
            if len(matches) == 1:
                return matches[0]
        return None

    @property
    def reverse(self) -> dict:
        rev = defaultdict(set)
        for a, targets in self.edges.items():
            for b in targets:
                rev[b].add(a)
        return rev

    def cycles(self) -> list:
        index, low, on, stack, out, counter = {}, {}, set(), [], [], [0]

        def visit(v):
            index[v] = low[v] = counter[0]; counter[0] += 1
            stack.append(v); on.add(v)
            for w in self.edges.get(v, ()):
                if w not in index:
                    visit(w); low[v] = min(low[v], low[w])
                elif w in on:
                    low[v] = min(low[v], index[w])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop(); on.discard(w); comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1:
                    out.append(sorted(comp))

        for v in sorted(self.files):
            if v not in index:
                visit(v)
        return out

    def dependents(self, module: str) -> set:
        """All modules that (transitively) import `module`."""
        rev, seen, todo = self.reverse, set(), [module]
        while todo:
            for p in rev.get(todo.pop(), ()):
                if p not in seen and p != module:
                    seen.add(p); todo.append(p)
        return seen

    def summary(self) -> dict:
        rev = self.reverse
        fan_in = {m: len(rev.get(m, ())) for m in self.files}
        fan_out = {m: len(self.edges.get(m, ())) for m in self.files}
        top = sorted(self.files, key=lambda m: -fan_in[m])[:5]
        ext = Counter(x for s in self.external.values() for x in s)
        return {"modules": len(self.files), "edges": sum(len(v) for v in self.edges.values()),
                "most_depended_on": [{"module": m, "imported_by": fan_in[m]} for m in top if fan_in[m]],
                "cycles": self.cycles(), "external_packages": sorted(ext),
                "entry_points": sorted(m for m in self.files if fan_in[m] == 0 and fan_out[m] > 0),
                "fan_out": fan_out}

    def to_mermaid(self) -> str:
        ids = {m: f"n{i}" for i, m in enumerate(sorted(self.files))}
        lines = ["graph LR"] + [f'    {i}["{m}"]' for m, i in ids.items()]
        for a in sorted(self.edges):
            for b in sorted(self.edges[a]):
                lines.append(f"    {ids[a]} --> {ids[b]}")
        return "\n".join(lines)

    def to_text(self) -> str:
        out = []
        for m in sorted(self.files):
            deps = sorted(self.edges.get(m, ()))
            out.append(f"{m}" + (f" -> {', '.join(deps)}" if deps else ""))
        return "\n".join(out)

    def explain(self, module: str) -> dict:
        if module not in self.files:
            matches = [m for m in self.files if m.endswith(module) or self.files[m].endswith(module)]
            if len(matches) != 1:
                raise KeyError(f"Module '{module}' not found. Known: {', '.join(sorted(self.files)[:15])}")
            module = matches[0]
        path = self.files[module]
        defs = [{"name": c.name, "kind": c.kind, "lines": f"{c.start_line}-{c.end_line}",
                 "summary": c.docstring.splitlines()[0] if c.docstring else ""}
                for c in self.chunks if c.file_path == path and c.kind in ("function", "class", "method")]
        imported_by = sorted(self.reverse.get(module, ()))
        imports = sorted(self.edges.get(module, ()))
        if not imported_by and imports:
            role = "entry point / top-level orchestrator (nothing imports it)"
        elif imported_by and not imports:
            role = "leaf utility (used by others, depends on nothing internal)"
        elif imported_by and imports:
            role = "middle layer (both depends on and is used by other modules)"
        else:
            role = "standalone module"
        return {"module": module, "file": path, "role": role, "imports": imports, "imported_by": imported_by,
                "transitive_dependents": sorted(self.dependents(module)),
                "external": sorted(self.external.get(module, ())), "defines": defs}


def most_called_functions(chunks, n: int = 5) -> list:
    defined = {c.name.split(".")[-1] for c in chunks if c.kind in ("function", "method")}
    counts = Counter()
    for c in chunks:
        for call in set(c.calls):
            short = call.split(".")[-1]
            if short in defined:
                counts[short] += 1
    return [{"function": f, "called_from": k} for f, k in counts.most_common(n)]
