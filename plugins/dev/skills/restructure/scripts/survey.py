#!/usr/bin/env python3
"""Measure where a codebase is hard to change, from git history and import lines.

  survey.py hotspots [--days 180] [--path DIR] [--top 15]
      Files changed most often, groups of files that keep changing together, and thin files (little code
      per public name). Prints JSON. "small": true means under 30 source files.
  survey.py evidence FILE [FILE ...] [--days 180]
      The numbers for one group of files: commits that touched it, commits that touched two or
      more of its files at once, source files changed in a typical such commit, and which files
      outside the group, and which tests, import it.

Run from anywhere inside the repository. Read-only. Counts are signals, not proof: importers are
found on import lines by file name, so dynamic imports and dependency injection are missed.
Merge commits, the first commit and commits touching more than 40 source files (reformatting, renames) are ignored.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
from collections import Counter
from itertools import combinations

SOURCE = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".go", ".rs", ".java",
          ".kt", ".rb", ".php", ".cs", ".swift", ".scala", ".ex", ".exs", ".c", ".cc", ".cpp", ".h", ".hpp"}
SKIP = re.compile(r"(^|/)(node_modules|vendor|dist|build|\.venv|venv|__pycache__|generated|migrations)/"
                  r"|\.min\.js$|\.d\.ts$|_pb2\.py$|\.pb\.go$|\.gen\.")
TEST = re.compile(r"(^|/)(tests?|spec|__tests__|e2e)/|(^|/)(test_[^/]*|conftest\.py)$"
                  r"|_test\.[a-z]+$|\.(test|spec)\.[a-z]+$|Tests?\.(java|kt|cs)$")
IMPORT = re.compile(r"^\s*(import|from|use|using|require|include|export\s.*\sfrom|#include|alias)\b"
                    r"|\brequire\s*\(|\bimport\s*\(|^\s*\}\s*from\s|^\s*(_\s+|\w+\s+)?\"[\w./-]+\"\s*$")
PUBLIC = re.compile(r"^(?:export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let|interface|type|enum)\s+\w+"
                    r"|(?:async\s+)?def\s+(?!_)\w+|class\s+(?!_)\w+"
                    r"|func\s+(?:\([^)]*\)\s*)?[A-Z]\w*|pub\s+(?:async\s+)?(?:fn|struct|enum|trait|type)\s+\w+"
                    r"|\s*public\s+[\w<>\[\], ]+\s+\w+\s*\()")
GENERIC = {"index", "__init__", "mod", "main", "lib"}
SMALL_REPO = 30
BULK = 40
MIN_COMMITS = 20


def git(root: str, *args: str) -> str:
    out = subprocess.run(["git", "-C", root, "-c", "core.quotePath=false", *args],
                         capture_output=True, text=True, errors="replace")
    if out.returncode != 0:
        sys.exit(f"git {args[0]} failed: {out.stderr.strip()}")
    return out.stdout


def repo_root() -> str:
    return git(".", "rev-parse", "--show-toplevel").strip()


def is_source(path: str) -> bool:
    return os.path.splitext(path)[1] in SOURCE and not SKIP.search(path)


def tracked(root: str) -> tuple[list[str], list[str]]:
    """(source files, test files) that git tracks and that exist on disk."""
    files = [f for f in git(root, "ls-files", "-z").split("\0")
             if f and is_source(f) and os.path.isfile(os.path.join(root, f))]
    return [f for f in files if not TEST.search(f)], [f for f in files if TEST.search(f)]


def commits(root: str, days: int, sources: set[str]) -> tuple[list[set[str]], str]:
    """The source files changed by each commit in the window, and what the window was."""
    def read(*extra: str) -> list[set[str]]:
        found = []
        for block in git(root, "log", "--no-merges", "--min-parents=1", "--name-only", "--format=%x01", *extra).split("\x01"):
            names = {n for n in block.split("\n") if n in sources}
            if 0 < len(names) <= BULK:
                found.append(names)
        return found

    recent = read(f"--since={days} days ago")
    if len(recent) >= MIN_COMMITS:
        return recent, f"the last {days} days"
    return read(), f"all history (under {MIN_COMMITS} commits in the last {days} days)"


def read_lines(root: str, path: str) -> list[str]:
    try:
        with open(os.path.join(root, path), encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return []


def shape(root: str, path: str) -> dict:
    lines = [l for l in read_lines(root, path) if l.strip()]
    public = sum(1 for l in lines if PUBLIC.match(l))
    return {"file": path, "lines": len(lines), "public": public}


def import_name(path: str) -> str:
    stem = os.path.basename(path).split(".")[0]
    if stem in GENERIC or path.endswith(".go"):
        return os.path.basename(os.path.dirname(path)) or stem
    return stem


def importers(root: str, group: list[str], others: list[str], every: list[str]) -> list[str]:
    """Files in `others` with an import line naming a file of the group."""
    names = Counter(import_name(f) for f in every)
    found = []
    for path in others:
        lines = [l for l in read_lines(root, path) if IMPORT.search(l)]
        for target in group:
            name, parent = import_name(target), os.path.basename(os.path.dirname(target))
            word = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
            hits = [l for l in lines if word.search(l)]
            if hits and names[name] > 1:  # several files share the name: want the folder too
                same_dir = os.path.dirname(path) == os.path.dirname(target)
                hits = [l for l in hits if same_dir or (parent and re.search(rf"\b{re.escape(parent)}\b", l))]
            if hits:
                found.append(path)
                break
    return found


def groups(linked: dict[tuple[str, str], int]) -> list[list[str]]:
    """Pairs merged into groups in which every file is linked to every other, strongest first.
    Requiring all links stops one busy file from chaining unrelated areas together."""
    out: list[list[str]] = []
    for pair in sorted(linked, key=lambda p: (-linked[p], p)):
        for g in out:
            if set(pair) <= set(g):
                break
            new = [f for f in pair if f not in g]
            if all(tuple(sorted((f, m))) in linked for f in new for m in g):
                g.extend(new)
                break
        else:
            out.append(list(pair))
    return [sorted(g) for g in out]


def hotspots(root: str, days: int, path: str | None, top: int) -> dict:
    sources, tests = tracked(root)
    if path:
        prefix = os.path.relpath(os.path.abspath(path), os.path.realpath(root)).rstrip("/") + "/"
        if prefix != "./":
            sources = [f for f in sources if f.startswith(prefix)]
    changes, window = commits(root, days, set(sources))
    churn = Counter(f for c in changes for f in c)
    pairs = Counter(p for c in changes for p in combinations(sorted(c), 2))
    linked = {p: n for p, n in pairs.items() if n >= 3 and n / min(churn[p[0]], churn[p[1]]) >= 0.5}
    together = [{"files": g, "commits_together": sum(1 for c in changes if len(c & set(g)) >= 2)}
                for g in groups(linked)]
    shapes = [shape(root, f) for f in sources]
    thin = sorted((s for s in shapes if s["public"] and s["lines"] / s["public"] <= 8),
                  key=lambda s: (-churn[s["file"]], s["lines"]))
    return {"window": window, "commits": len(changes), "source_files": len(sources),
            "test_files": len(tests), "small": len(sources) < SMALL_REPO,
            "most_changed": [{"file": f, "commits": n} for f, n in churn.most_common(top)],
            "changed_together": together[:top],
            "thin_files": [{**s, "commits": churn[s["file"]]} for s in thin[:top]]}


def evidence(root: str, group: list[str], days: int) -> dict:
    sources, tests = tracked(root)
    missing = [f for f in group if f not in sources]
    if missing:
        sys.exit(f"not tracked source files: {', '.join(missing)} (paths are from the repository root)")
    changes, window = commits(root, days, set(sources))
    wanted = set(group)
    touching = [c for c in changes if c & wanted]
    several = [c for c in touching if len(c & wanted) >= 2]
    return {"files": group, "window": window, "commits": len(touching), "commits_together": len(several),
            "files_per_change": statistics.median([len(c) for c in several]) if several else 0,
            "lines": sum(shape(root, f)["lines"] for f in group),
            "public": sum(shape(root, f)["public"] for f in group),
            "importers": importers(root, group, [f for f in sources if f not in wanted], sources),
            "tests": importers(root, group, tests, sources)}


def main() -> int:
    ap = argparse.ArgumentParser(description="Measure where a codebase is hard to change.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("hotspots")
    p.add_argument("--days", type=int, default=180)
    p.add_argument("--path")
    p.add_argument("--top", type=int, default=15)
    p = sub.add_parser("evidence")
    p.add_argument("files", nargs="+")
    p.add_argument("--days", type=int, default=180)
    a = ap.parse_args()
    root = repo_root()
    data = hotspots(root, a.days, a.path, a.top) if a.cmd == "hotspots" else evidence(root, a.files, a.days)
    print(json.dumps(data, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
