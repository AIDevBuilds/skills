#!/usr/bin/env python3
"""Run and record the evidence for each test-first slice: red, green, undo check.

  proof_log.py start <slice> --name "what it adds"       checkpoint the tree before the slice
  proof_log.py red <slice> --expect TEXT [...] -- CMD     run CMD; RED only if it fails for the right reason
  proof_log.py green <slice> [--label suite] -- CMD       run CMD; GREEN only if it passes, tests ran and
                                                          the output reports no failure
  proof_log.py undo-check <slice> --files F [...] -- CMD  put F back as they were at `start`, run CMD,
                                                          restore F; the test must fail again
  proof_log.py report [--json]                            evidence table for every slice
  proof_log.py reset                                      print the report, then forget every slice

Exit 0 when the run proves what was asked, 1 when it does not, 2 on a usage or git error.
State lives in the system temp folder, keyed by the repo path; nothing is written to the repo
except during undo-check, which restores every file it touched before it exits.
Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# Failures that mean the test never reached its assertion: setup, import, compile errors.
SETUP_ERRORS = [
    r"ModuleNotFoundError", r"ImportError", r"SyntaxError", r"IndentationError",
    r"errors? during collection", r"ERROR collecting", r"fixture '[^']+' not found",
    r"NameError: name '[^']+' is not defined",
    r"Cannot find module", r"Failed to load url", r"Failed to resolve import",
    r"ReferenceError: [\w$]+ is not defined", r"TypeError: [\w.$]+ is not a function",
    r"is not a constructor", r"Transform failed", r"error TS\d{4}:",
    r"\bundefined: \w+", r"\[build failed\]", r"\[setup failed\]", r"cannot find package",
    r"no required module provides package", r"error\[E\d{4}\]", r"could not compile",
]
# Output that means no test ran at all.
NO_TESTS = [
    r"no tests ran", r"collected 0 items", r"No test files found", r"No tests found",
    r"no tests to run", r"\[no test files\]", r"running 0 tests", r"\bRan 0 tests\b",
]
# Summary lines that report a failure or an error although the command exited 0, which happens when a
# pipe (`| tail`) or `|| true` hides the exit code. Anchored to each runner's own summary, so a
# passing test that prints "2 failed logins" stays green.
HIDDEN_FAILURES = [
    r"(?m)^=*\s*(?:\d+ [a-z ]+, )*[1-9]\d* (?:failed|errors?)(?:, \d+ [a-z ]+)* in \d[\d.]*s\b",  # pytest
    r"\b[1-9]\d* errors? during collection\b",                                # pytest
    r"(?m)^FAILED \((?:failures|errors|unexpected successes)=[1-9]\d*",        # unittest
    r"(?m)^\s*(?:Tests|Test Files|Test Suites):?\s+[1-9]\d* failed\b",         # jest, vitest
    r"(?m)^\s+[1-9]\d* failing\b",                                            # mocha
    r"(?m)^test result: FAILED",                                               # cargo
    r"(?m)^--- FAIL: \S+", r"(?m)^FAIL(?=\t|$)",                               # go
]
# What the shell or Python prints when the test runner itself is missing.
NOT_FOUND = re.compile(r"command not found(?:: \S+)?$|^\S*sh: (?:\d+: )?\S+: not found$|"
                       r"^\S*python[\d.]*(?:\.exe)?: No module named \S+$")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
EXCERPT_LINES = 14


def git(root: Path | None, *args: str, check: bool = True) -> str:
    cmd = ["git"] + (["-C", str(root)] if root else []) + list(args)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"error: git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def repo_root() -> Path:
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if r.returncode != 0:
        print("error: not inside a git repository", file=sys.stderr)
        raise SystemExit(2)
    return Path(r.stdout.strip())


def state_dir(root: Path) -> Path:
    base = Path(os.environ.get("PROVE_BUILD_STATE") or Path(tempfile.gettempdir()) / "prove-build")
    return base / hashlib.sha1(str(root).encode()).hexdigest()[:16]


def load(root: Path) -> dict:
    f = state_dir(root) / "state.json"
    return json.loads(f.read_text()) if f.exists() else {"repo": str(root), "slices": {}}


def save(root: Path, state: dict) -> None:
    d = state_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    (d / "state.json").write_text(json.dumps(state, indent=2))


def run(cmd: list[str], root: Path, timeout: int) -> tuple[int, str, float]:
    t0 = time.time()
    try:
        r = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout)
        out, code = (r.stdout or "") + (r.stderr or ""), r.returncode
    except subprocess.TimeoutExpired as e:
        out = ((e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""))
        out, code = out + f"\n[proof_log: timed out after {timeout}s]", 124
    except FileNotFoundError:
        out, code = f"[proof_log: command not found: {cmd[0]}]", 127
    return code, out, round(time.time() - t0, 1)


def first(patterns: list[str], text: str, skip: list[str] = ()) -> str | None:
    for p in patterns:
        if any(re.search(p, s) for s in skip):
            continue
        m = re.search(p, text)
        if m:
            return m.group(0)
    return None


def excerpt(out: str, anchors: list[str]) -> str:
    lines = out.splitlines()
    for a in anchors:
        for i, line in enumerate(lines):
            if a and a in line:
                lo = max(0, i - 4)
                return "\n".join(lines[lo:lo + EXCERPT_LINES])
    return "\n".join(lines[-EXCERPT_LINES:])


def judge_red(code: int, out: str, expect: list[str]) -> tuple[bool, str]:
    if code == 0:
        return False, "the command passed: the test does not reach the new behaviour, or it already exists"
    if code in (124, 127):
        return False, "the command did not run to the end (timeout or not found)"
    if code == 5 or first(NO_TESTS, out):
        return False, "no test ran: check the path or the test-name filter"
    err = first(SETUP_ERRORS, out, skip=expect)
    if err:
        return False, (f"failed before any assertion ({err!r}): add the missing import, stub or fixture "
                       "so the test fails on its assertion")
    missing = [e for e in expect if e not in out]
    if missing:
        return False, f"failed, but the output does not contain {missing!r}: it may be failing for another reason"
    return True, "fails on the expected assertion"


def judge_green(code: int, out: str) -> tuple[bool, str]:
    if code != 0:
        return False, f"the command failed (exit {code})"
    out = ANSI.sub("", out)
    hidden = first(HIDDEN_FAILURES, out)
    if hidden:
        return False, (f"exit 0, but the output reports {hidden.strip('= ')!r}: a pipe or `|| true` hid the "
                       "exit code; run the test command without it")
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if lines and all(NOT_FOUND.search(l) for l in lines):
        return False, "exit 0, but the test command was not found, so no test ran"
    if first(NO_TESTS, out):
        return False, "exit 0 but no test ran: check the path or the filter"
    return True, "passes"


def record(state: dict, sid: str, entry: dict) -> None:
    state["slices"][sid].setdefault("runs", []).append(entry)


def need_slice(state: dict, sid: str) -> dict:
    if sid not in state["slices"]:
        print(f"error: slice {sid!r} not started; run: proof_log.py start {sid} --name ...", file=sys.stderr)
        raise SystemExit(2)
    return state["slices"][sid]


def cmd_start(a, root: Path) -> int:
    state = load(root)
    if a.slice in state["slices"] and not a.force:
        print(f"error: slice {a.slice!r} exists; use another id or --force", file=sys.stderr)
        return 2
    sha = git(root, "stash", "create").strip() or git(root, "rev-parse", "HEAD").strip()
    copy = state_dir(root) / "untracked" / a.slice
    if copy.exists():
        shutil.rmtree(copy)
    untracked = [p for p in git(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0") if p]
    for rel in untracked:
        src = root / rel
        if src.is_file() and src.stat().st_size <= 2_000_000:
            dst = copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    state["slices"][a.slice] = {"name": a.name, "checkpoint": sha, "untracked": str(copy),
                                "started": time.strftime("%Y-%m-%d %H:%M:%S"), "runs": []}
    save(root, state)
    print(f"slice {a.slice} started: checkpoint {sha[:10]}, {len(untracked)} untracked file(s) copied")
    return 0


def cmd_red(a, root: Path) -> int:
    state = load(root)
    need_slice(state, a.slice)
    code, out, secs = run(a.cmd, root, a.timeout)
    ok, why = judge_red(code, out, a.expect)
    ex = excerpt(out, a.expect)
    record(state, a.slice, {"kind": "red", "cmd": " ".join(a.cmd), "exit": code, "ok": ok, "why": why,
                            "expect": a.expect, "excerpt": ex, "seconds": secs})
    save(root, state)
    print(f"{'RED' if ok else 'NOT RED'}: {why} (exit {code}, {secs}s)\n---\n{ex}")
    return 0 if ok else 1


def cmd_green(a, root: Path) -> int:
    state = load(root)
    need_slice(state, a.slice)
    code, out, secs = run(a.cmd, root, a.timeout)
    ok, why = judge_green(code, out)
    ex = excerpt(out, [])
    record(state, a.slice, {"kind": a.label, "cmd": " ".join(a.cmd), "exit": code, "ok": ok, "why": why,
                            "excerpt": ex, "seconds": secs})
    save(root, state)
    print(f"{'GREEN' if ok else 'NOT GREEN'} ({a.label}): {why} (exit {code}, {secs}s)\n---\n{ex}")
    return 0 if ok else 1


def checkpoint_bytes(root: Path, sl: dict, rel: str) -> bytes | None:
    r = subprocess.run(["git", "-C", str(root), "show", f"{sl['checkpoint']}:{rel}"], capture_output=True)
    if r.returncode == 0:
        return r.stdout
    copy = Path(sl["untracked"]) / rel
    return copy.read_bytes() if copy.is_file() else None


def cmd_undo(a, root: Path) -> int:
    state = load(root)
    sl = need_slice(state, a.slice)
    rels = []
    for f in a.files:
        p = (root / f).resolve() if not Path(f).is_absolute() else Path(f).resolve()
        try:
            rels.append(p.relative_to(root.resolve()).as_posix())
        except ValueError:
            print(f"error: {f} is outside the repository", file=sys.stderr)
            return 2
    now, then = {}, {}
    for rel in rels:
        p = root / rel
        now[rel] = p.read_bytes() if p.is_file() else None
        then[rel] = checkpoint_bytes(root, sl, rel)
    changed = [r for r in rels if now[r] != then[r]]
    if not changed:
        print("error: none of these files changed since the slice started: nothing to undo", file=sys.stderr)
        return 2
    backup = state_dir(root) / "undo-backup" / a.slice
    if backup.exists():
        shutil.rmtree(backup)
    for rel in changed:
        if now[rel] is not None:
            (backup / rel).parent.mkdir(parents=True, exist_ok=True)
            (backup / rel).write_bytes(now[rel])
    modes = {r: (root / r).stat().st_mode for r in changed if now[r] is not None}
    print(f"undo-check: putting back {len(changed)} file(s) as at slice start; copies in {backup}")
    try:
        for rel in changed:
            p = root / rel
            if then[rel] is None:
                p.unlink(missing_ok=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(then[rel])
        code, out, secs = run(a.cmd, root, a.timeout)
    finally:
        for rel in changed:
            p = root / rel
            if now[rel] is None:
                p.unlink(missing_ok=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(now[rel])
                os.chmod(p, modes[rel])
    restored = all(((root / r).read_bytes() if (root / r).is_file() else None) == now[r] for r in changed)
    if not restored:
        print(f"error: restore incomplete; copies are in {backup}", file=sys.stderr)
        return 2
    if code == 0 and not first(NO_TESTS, out):
        ok, why = False, ("STILL GREEN with the change undone: the test does not depend on it "
                          "(it may pass by construction, or test the wrong thing)")
    elif code in (124, 127) or first(NO_TESTS, out):
        ok, why = False, "the command did not run any test with the change undone"
    else:
        ok, why = True, "fails again with the change undone, passes with it"
    ex = excerpt(out, [])
    record(state, a.slice, {"kind": "undo-check", "cmd": " ".join(a.cmd), "files": changed, "exit": code,
                            "ok": ok, "why": why, "excerpt": ex, "seconds": secs})
    save(root, state)
    print(f"{'PROVEN' if ok else 'NOT PROVEN'}: {why} (exit {code}, {secs}s); files restored\n---\n{ex}")
    return 0 if ok else 1


def last(runs: list[dict], kind: str) -> dict | None:
    hits = [r for r in runs if r["kind"] == kind]
    return hits[-1] if hits else None


def cmd_report(a, root: Path) -> int:
    state = load(root)
    if a.json:
        print(json.dumps(state, indent=2))
        return 0
    if not state["slices"]:
        print("no slices recorded for this repository")
        return 0
    mark = lambda r: "-" if r is None else ("yes" if r["ok"] else "NO")
    print("| Slice | What it adds | Red for the right reason | Green | Suite | Undo check |")
    print("|---|---|---|---|---|---|")
    for sid, sl in state["slices"].items():
        runs = sl.get("runs", [])
        print(f"| {sid} | {sl['name']} | {mark(last(runs, 'red'))} | {mark(last(runs, 'test'))} "
              f"| {mark(last(runs, 'suite'))} | {mark(last(runs, 'undo-check'))} |")
    for sid, sl in state["slices"].items():
        red = last(sl.get("runs", []), "red")
        if red:
            first_line = next((l for l in red["excerpt"].splitlines() if any(e in l for e in red["expect"])), "")
            print(f"\n{sid} red: `{red['cmd']}` (exit {red['exit']}): {first_line.strip()[:160]}")
    return 0


def cmd_reset(a, root: Path) -> int:
    if load(root)["slices"]:
        print("Final evidence before clearing:\n")
        cmd_report(argparse.Namespace(json=False), root)
        print()
    d = state_dir(root)
    if d.exists():
        shutil.rmtree(d)
    print("cleared")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cmd = []
    if "--" in argv:
        i = argv.index("--")
        argv, cmd = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="op", required=True)
    s = sub.add_parser("start"); s.add_argument("slice"); s.add_argument("--name", required=True)
    s.add_argument("--force", action="store_true")
    for name in ("red", "green", "undo-check"):
        p = sub.add_parser(name); p.add_argument("slice"); p.add_argument("--timeout", type=int, default=600)
        if name == "red":
            p.add_argument("--expect", action="append", required=True,
                           help="text the failure must show: the assertion message or the test name")
        if name == "green":
            p.add_argument("--label", choices=["test", "suite"], default="test")
        if name == "undo-check":
            p.add_argument("--files", nargs="+", required=True, help="the production files of this slice")
    r = sub.add_parser("report"); r.add_argument("--json", action="store_true")
    sub.add_parser("reset")
    a = ap.parse_args(argv)
    if a.op in ("red", "green", "undo-check") and not cmd:
        ap.error(f"{a.op} needs the test command after --")
    if len(cmd) == 1 and " " in cmd[0].strip():
        cmd = shlex.split(cmd[0])  # a command passed as one string, e.g. an unsplit "$T" in zsh
    a.cmd = cmd
    root = repo_root()
    return {"start": cmd_start, "red": cmd_red, "green": cmd_green, "undo-check": cmd_undo,
            "report": cmd_report, "reset": cmd_reset}[a.op](a, root)


if __name__ == "__main__":
    sys.exit(main())
