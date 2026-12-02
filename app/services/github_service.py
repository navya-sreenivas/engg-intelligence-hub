"""Milestone 6: clone GitHub repositories, read commits, and map changes to code."""
from __future__ import annotations

import base64
import os
import re
import subprocess
from pathlib import Path

GITHUB_URL = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
SHA_RE = re.compile(r"^(HEAD|[0-9a-fA-F]{4,40})$")


class GitError(Exception):
    pass


def _git(repo, *args, auth: bool = False) -> str:
    cmd = ["git"]
    token = os.getenv("GITHUB_TOKEN")
    if auth and token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        cmd += ["-c", f"http.extraHeader=Authorization: Basic {basic}"]
    cmd += list(args)
    try:
        proc = subprocess.run(cmd, cwd=repo, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=300)
    except FileNotFoundError as exc:
        raise GitError("git is not installed or not on PATH") from exc
    if proc.returncode != 0:
        raise GitError(proc.stderr.strip() or "git command failed")
    return proc.stdout


def clone_repo(url: str, dest_root, depth: int = 200) -> Path:
    m = GITHUB_URL.match(url.strip())
    if not m:
        raise GitError("Only https://github.com/<owner>/<repo> URLs are supported.")
    owner, name = m.group(1), m.group(2)
    dest = Path(dest_root).resolve() / f"{owner}__{name}"
    clean = f"https://github.com/{owner}/{name}.git"
    if (dest / ".git").is_dir():
        _git(dest, "pull", "--ff-only", auth=True)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        _git(dest.parent, "clone", "--depth", str(depth), clean, str(dest), auth=True)
    return dest


def recent_commits(repo, n: int = 10) -> list:
    out = _git(repo, "log", f"-{int(n)}", "--name-status", "--pretty=format:%x1e%H%x1f%an%x1f%aI%x1f%s")
    commits = []
    for rec in out.split("\x1e"):
        if not rec.strip():
            continue
        header, _, rest = rec.partition("\n")
        sha, author, date, subject = (header.split("\x1f") + ["", "", "", ""])[:4]
        files = []
        for line in rest.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2:
                files.append({"status": parts[0][0], "path": parts[-1]})
        commits.append({"sha": sha, "short": sha[:8], "author": author, "date": date,
                        "subject": subject, "files": files})
    return commits


def commit_diff(repo, sha: str) -> list:
    """Returns [{path, added, deleted, ranges:[(start,end)]}] using new-side line numbers."""
    if not SHA_RE.match(sha):
        raise GitError("Invalid commit reference.")
    out = _git(repo, "show", "--unified=0", "--format=", "--no-color", sha)
    files, cur = [], None
    for line in out.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            if path == "/dev/null":
                cur = None
                continue
            cur = {"path": path[2:] if path.startswith("b/") else path, "added": 0, "deleted": 0, "ranges": []}
            files.append(cur)
        elif line.startswith("--- ") or line.startswith("diff --git"):
            continue
        elif line.startswith("@@") and cur is not None:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                start, count = int(m.group(1)), int(m.group(2)) if m.group(2) is not None else 1
                cur["ranges"].append((start, start + max(count, 1) - 1))
        elif cur is not None and line.startswith("+"):
            cur["added"] += 1
        elif cur is not None and line.startswith("-"):
            cur["deleted"] += 1
    return files


def analyze_commit(repo, sha: str, chunks, graph) -> dict:
    from app.services.architecture import module_name_for
    info = _git(repo, "show", "-s", "--format=%H%x1f%an%x1f%aI%x1f%s", sha).strip().split("\x1f")
    diff = commit_diff(repo, sha)
    affected, impacted, files_out = [], set(), []
    for f in diff:
        hit = []
        for c in chunks:
            if c.file_path == f["path"] and c.kind in ("function", "method", "class") and any(
                    s <= c.end_line and e >= c.start_line for s, e in f["ranges"]):
                hit.append({"name": c.name, "kind": c.kind, "file": c.file_path,
                            "start_line": c.start_line, "end_line": c.end_line})
        affected.extend(hit)
        if f["path"].endswith(".py"):
            impacted |= graph.dependents(module_name_for(f["path"]))
        files_out.append({"path": f["path"], "added": f["added"], "deleted": f["deleted"],
                          "functions_touched": [h["name"] for h in hit]})
    total = sum(f["added"] + f["deleted"] for f in diff)
    changed_mods = {module_name_for(f["path"]) for f in diff if f["path"].endswith(".py")}
    impacted -= changed_mods
    tests_changed = any("test" in f["path"].lower() for f in diff)
    points = len(diff) + total // 40 + len(impacted) + (0 if tests_changed else 1)
    risk = "low" if points < 4 else "medium" if points < 9 else "high"
    notes = []
    if not tests_changed and any(f["path"].endswith(".py") for f in diff):
        notes.append("No test files were modified in this commit.")
    if impacted:
        notes.append(f"{len(impacted)} module(s) depend on the changed code: {', '.join(sorted(impacted))}.")
    notes.append("Function mapping uses the currently indexed version of the code; re-scan after checkout for older commits.")
    return {"sha": info[0], "author": info[1], "date": info[2], "subject": info[3] if len(info) > 3 else "",
            "files": files_out, "lines_changed": total, "functions_affected": affected,
            "impacted_modules": sorted(impacted), "risk": risk, "notes": notes}
