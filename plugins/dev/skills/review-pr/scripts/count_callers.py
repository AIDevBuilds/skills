#!/usr/bin/env python3
"""Count where each symbol is used in a repo, for the review-pr blast-radius lens.

    python3 count_callers.py [--root DIR] SYMBOL [SYMBOL ...]

Prints one tab-separated row per symbol: symbol, call_sites, files, test_refs, definitions.
call_sites leaves out definitions, import lines and export lists; test_refs is the part of call_sites that
sits in test files. Word matches only, so dynamic calls (getattr, reflection, string dispatch)
are not counted. Uses `git grep` inside a git repo (tracked files only), a plain walk otherwise.
Exit codes: 0 ok, 2 bad arguments.
"""
import argparse
import os
import re
import subprocess
import sys

SKIP_DIRS = {".git", "node_modules", "vendor", "dist", "build", ".venv", "venv", "__pycache__"}
TEST_PATH = re.compile(r"(^|/)(tests?|spec|__tests__)(/|$)|(^|/)test_[^/]*$|_test\.[a-z]+$|\.(test|spec)\.[a-z]+$")
IMPORT_LINE = re.compile(r"^\s*(import\b|from\s+\S+\s+import\b|export\s+\{|export\s+\*|use\s|require\b|#include\b"
                         r"|module\.exports\b|exports\.\w+\s*=(?!=)|__all__\b)|\brequire\(")


def definition_re(sym):
    s = re.escape(sym)
    return re.compile(
        r"^\s*(export\s+)?(default\s+)?(async\s+)?(pub(\(\w+\))?\s+)?"
        r"(def|function|class|fn|func|interface|type|enum|struct|trait|const|let|var|val)\s+"
        + s + r"\b"
        r"|^\s*" + s + r"\s*(:[^=]*)?=(?!=)"
        r"|^\s*func\s+\([^)]*\)\s+" + s + r"\b"
    )


def search(root, sym):
    """Yield (path, line text) for word matches of sym."""
    try:
        out = subprocess.run(["git", "-C", root, "grep", "-n", "-w", "-I", "-F", "-e", sym],
                             capture_output=True, text=True)
        if out.returncode in (0, 1):
            for row in out.stdout.splitlines():
                path, _, rest = row.partition(":")
                _, _, text = rest.partition(":")
                yield path, text
            return
    except FileNotFoundError:
        pass
    word = re.compile(r"(?<![\w$])" + re.escape(sym) + r"(?![\w$])")
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            p = os.path.join(d, f)
            try:
                with open(p, encoding="utf-8") as fh:
                    for text in fh:
                        if word.search(text):
                            yield os.path.relpath(p, root), text.rstrip("\n")
            except (UnicodeDecodeError, OSError):
                continue


def count(root, sym):
    is_def = definition_re(sym)
    sites, files, tests, defs = 0, set(), 0, 0
    for path, text in search(root, sym):
        if is_def.search(text):
            defs += 1
        elif IMPORT_LINE.search(text):
            continue
        else:
            sites += 1
            files.add(path)
            if TEST_PATH.search(path):
                tests += 1
    return {"symbol": sym, "call_sites": sites, "files": len(files), "test_refs": tests, "definitions": defs}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("symbols", nargs="+")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.root):
        print(f"not a folder: {a.root}", file=sys.stderr)
        return 2
    print("symbol\tcall_sites\tfiles\ttest_refs\tdefinitions")
    for sym in a.symbols:
        if not re.fullmatch(r"[\w$.]+", sym):
            print(f"not a symbol name: {sym!r}", file=sys.stderr)
            return 2
        r = count(a.root, sym.split(".")[-1])
        print(f"{sym}\t{r['call_sites']}\t{r['files']}\t{r['test_refs']}\t{r['definitions']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
