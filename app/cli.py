"""Command line interface: scan, search, ask, debug, graph, commits, impact, serve."""
from __future__ import annotations

import argparse
import json
import sys

from app.services.assistant import ref
from app.services.hub import Hub, HubError, default_index_path


def _print_results(results: list) -> None:
    if not results:
        print("No relevant code found.")
    for i, r in enumerate(results, 1):
        c = r["chunk"]
        print(f"[{i}] {c.name}  ({c.kind}, score {r['score']})")
        print(f"    File: {c.file_path}\n    Lines: {c.start_line}-{c.end_line}")
        snippet = c.text.splitlines()[:12]
        print("\n".join("    | " + line for line in snippet))
        if len(c.text.splitlines()) > 12:
            print("    | ...")
        print()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m app.cli", description="Engineering Intelligence Hub")
    p.add_argument("--index", default=None, help="Path to the JSONL index (default: data/indexed_repo.jsonl)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("scan", help="Scan and index a repository")
    s.add_argument("--repo-path"); s.add_argument("--repo-url", help="https://github.com/owner/repo")
    s.add_argument("--output", help="Index output path (same as --index)")

    s = sub.add_parser("search", help="Search the indexed code")
    s.add_argument("--query", required=True); s.add_argument("--top-k", type=int, default=5)
    s.add_argument("--mode", choices=["hybrid", "keyword", "semantic"], default="hybrid")

    s = sub.add_parser("ask", help="Ask a question about the codebase")
    s.add_argument("question"); s.add_argument("--top-k", type=int, default=6)

    s = sub.add_parser("debug", help="Analyse a Python traceback")
    s.add_argument("--file"); s.add_argument("--text"); s.add_argument("--no-llm", action="store_true")

    s = sub.add_parser("graph", help="Show module dependencies")
    s.add_argument("--format", choices=["text", "mermaid", "json"], default="text")
    s.add_argument("--module", help="Explain one module"); s.add_argument("--save", help="Write Mermaid markdown to this file")

    s = sub.add_parser("commits", help="List recent commits"); s.add_argument("-n", type=int, default=10)
    s = sub.add_parser("impact", help="Analyse the impact of a commit"); s.add_argument("sha", nargs="?", default="HEAD")
    s = sub.add_parser("serve", help="Run the REST API")
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8000)
    return p


def run(args) -> int:
    if args.command == "serve":
        import uvicorn
        uvicorn.run("app.api:app", host=args.host, port=args.port)
        return 0
    index = getattr(args, "output", None) or args.index or default_index_path()
    hub = Hub(index)
    if args.command == "scan":
        stats = hub.scan(repo_path=args.repo_path, repo_url=args.repo_url)
        print(f"Scanned repository: {stats['repo_path']}\n")
        print(f"Files indexed: {stats['files']} (skipped {stats['skipped']})")
        print(f"Created {stats['chunks']} code chunks\n")
        print(f"Saved index to: {stats['index_path']}")
        print(f"Embeddings: {stats['embedding_provider']}")
    elif args.command == "search":
        _print_results(hub.search(args.query, args.top_k, args.mode))
    elif args.command == "ask":
        res = hub.ask(args.question, args.top_k)
        print(res["answer"], "\n\nSources:")
        for s in res["sources"]:
            print(f"  - {s['file']}:{s['start_line']}-{s['end_line']} ({s['kind']} {s['name']})")
        print(f"\n[mode: {res['mode']}]")
    elif args.command == "debug":
        if args.text:
            text = args.text
        elif args.file:
            text = open(args.file, encoding="utf-8", errors="replace").read()
        else:
            text = sys.stdin.read()
        from app.services.debugger import format_report
        print(format_report(hub.debug(text, use_llm=not args.no_llm)))
    elif args.command == "graph":
        if args.module:
            info = hub.explain_module(args.module)
            print(json.dumps(info, indent=2))
            return 0
        g = hub.graph()
        if args.format == "json":
            print(json.dumps(g.summary(), indent=2))
        elif args.format == "mermaid":
            print(g.to_mermaid())
        else:
            print(g.to_text())
            summ = g.summary()
            print(f"\nModules: {summ['modules']}  Imports between modules: {summ['edges']}")
            print("Circular dependencies:", summ["cycles"] or "none")
            print("External packages:", ", ".join(summ["external_packages"]) or "none")
        if args.save:
            with open(args.save, "w", encoding="utf-8") as f:
                f.write("```mermaid\n" + g.to_mermaid() + "\n```\n")
            print(f"\nSaved Mermaid diagram to {args.save} (open with VS Code Markdown preview + Mermaid extension)")
    elif args.command == "commits":
        for c in hub.commits(args.n):
            print(f"{c['short']}  {c['date'][:10]}  {c['author']}: {c['subject']}  ({len(c['files'])} files)")
    elif args.command == "impact":
        r = hub.commit_impact(args.sha)
        print(f"Commit {r['sha'][:8]} by {r['author']}: {r['subject']}")
        print(f"Risk: {r['risk'].upper()}   Lines changed: {r['lines_changed']}\n")
        for f in r["files"]:
            print(f"  {f['path']}  +{f['added']} -{f['deleted']}  touches: {', '.join(f['functions_touched']) or '-'}")
        if r["impacted_modules"]:
            print("\nImpacted modules:", ", ".join(r["impacted_modules"]))
        for n in r["notes"]:
            print(" *", n)
        if r.get("ai_summary"):
            print("\nAI summary:\n" + r["ai_summary"])
    return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        return run(build_parser().parse_args(argv))
    except HubError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
