#!/usr/bin/env python3
"""Run one command and list the repository's own functions it called.

  trace.py [--timeout 60] [--under src/] -- python3 -m unittest tests.test_auth
  trace.py -- node --test test/auth.test.js

Python: functions in the order of their first call. Node: functions with their call counts, from the
engine's own coverage; it records no order. Other languages are not supported. Nothing is installed
and tracing changes no file of yours; the command does whatever it does, so give it a test. Prints
the list and the path of a JSON file for `explain.py render --trace`.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlparse

SKIP = {"node_modules", ".venv", "venv", "site-packages", ".git"}

# Loaded by every Python the command starts, through PYTHONPATH.
HOOK = '''
import atexit, json, os, sys, threading
_root, _out, _seen, _real = os.environ["WALK_ROOT"], os.environ["WALK_OUT"], {}, {}
def _watch(frame, event, arg):
    if event != "call":
        return
    c = frame.f_code
    f = _real.get(c.co_filename)
    if f is None:  # "<frozen os>" and the like are not files
        f = _real[c.co_filename] = "" if c.co_filename.startswith("<") else os.path.realpath(c.co_filename)
    if not f.startswith(_root) or c.co_name.startswith("<"):
        return
    k = (f, c.co_name, c.co_firstlineno)
    _seen[k] = _seen.get(k, 0) + 1
def _save():
    sys.setprofile(None)
    with open(os.path.join(_out, "py-%d.json" % os.getpid()), "w") as h:
        json.dump([list(k) + [n] for k, n in list(_seen.items())], h)
atexit.register(_save)
threading.setprofile(_watch)
sys.setprofile(_watch)
'''


def python_calls(out: Path) -> list[dict]:
    """A dict keeps insertion order, so each file lists its functions by first call."""
    return [{"file": r[0], "name": r[1], "line": r[2], "calls": r[3]}
            for f in sorted(out.glob("py-*.json"), key=lambda p: p.stat().st_mtime)
            for r in json.loads(f.read_text(encoding="utf-8"))]


def node_calls(out: Path) -> list[dict]:
    rows = []
    for f in out.glob("coverage-*.json"):
        for script in json.loads(f.read_text(encoding="utf-8")).get("result", []):
            url = script["url"].split("?")[0]
            path = unquote(urlparse(url).path) if url.startswith("file:") else url
            if not os.path.isabs(path):
                continue
            rows += [{"file": os.path.realpath(path), "name": fn["functionName"], "calls": fn["ranges"][0]["count"]}
                     for fn in script["functions"] if fn["functionName"] and fn["ranges"][0]["count"]]
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="List the repository's functions a command calls.")
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--under", default="", help="only functions in this folder")
    ap.add_argument("command", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        ap.error("give the command after --")
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
    root = os.path.realpath(top or ".") + os.sep
    work = Path(tempfile.mkdtemp(prefix="walkthrough-trace-"))
    (work / "hook").mkdir()
    (work / "hook" / "sitecustomize.py").write_text(HOOK, encoding="utf-8")
    env = {**os.environ, "WALK_ROOT": root, "WALK_OUT": str(work), "NODE_V8_COVERAGE": str(work),
           "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": os.pathsep.join(filter(None, [str(work / "hook"), os.environ.get("PYTHONPATH")])),
           "PYTEST_ADDOPTS": (os.environ.get("PYTEST_ADDOPTS", "") + " -p no:cacheprovider").strip()}
    try:
        run = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=a.timeout, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        sys.exit(f"command not found: {cmd[0]}")
    except subprocess.TimeoutExpired:
        sys.exit(f"stopped after {a.timeout} s; trace one smaller test")
    python, node = python_calls(work), node_calls(work)
    seen: dict[tuple, dict] = {}
    for r in python + node:
        rel = r["file"][len(root):]
        if not r["file"].startswith(root) or SKIP & set(rel.split("/")) or not rel.startswith(a.under):
            continue
        key = (rel, r["name"], r.get("line"))
        if key in seen:
            seen[key]["calls"] += r["calls"]
        else:
            seen[key] = {**r, "file": rel}
    rows = list(seen.values())
    ordered = all("line" in r for r in rows)
    (work / "trace.json").write_text(json.dumps(
        {"command": shlex.join(cmd), "exit": run.returncode, "ordered": ordered, "functions": rows}), encoding="utf-8")
    print(f"exit {run.returncode}: {shlex.join(cmd)}")
    if run.returncode:
        print("\n".join((run.stdout + run.stderr).strip().splitlines()[-15:]))
    if not rows:
        print("no function of this repository was seen; only python and node commands can be traced")
        return 1
    print("in order of first call:" if ordered else "called (no order recorded):")
    for r in rows[:80]:
        print(f"  {r['file']}{':' + str(r['line']) if r.get('line') else ''} {r['name']} x{r['calls']}")
    if len(rows) > 80:
        print(f"  ... {len(rows) - 80} more in the file; narrow it with --under")
    print(f"trace: {work / 'trace.json'}")
    return 0 if run.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
