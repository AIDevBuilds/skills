#!/usr/bin/env python3
"""Run a command N times and report how often it fails. For flaky bugs: measure before, measure after.

  run_n.py [-n 50] [--stop-on-fail] [--timeout 120] -- <command ...>

Prints one character per run (. pass, F fail, T timeout), then the counts, the failure rate, and
the last lines of the first failing run's output. Exit 0 when every run passed, 1 otherwise.
Standard library only.
"""
from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
import time


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--" not in argv:
        print("usage: run_n.py [-n N] [--stop-on-fail] [--timeout S] -- <command ...>", file=sys.stderr)
        return 2
    i = argv.index("--")
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=50)
    ap.add_argument("--stop-on-fail", action="store_true")
    ap.add_argument("--timeout", type=int, default=120)
    a = ap.parse_args(argv[:i])
    cmd = argv[i + 1:]
    if len(cmd) == 1 and " " in cmd[0].strip():
        cmd = shlex.split(cmd[0])
    if not cmd:
        print("error: no command after --", file=sys.stderr)
        return 2
    passed = failed = timed_out = 0
    first_fail = ""
    t0 = time.time()
    for _ in range(a.n):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=a.timeout)
            ok, out = r.returncode == 0, (r.stdout or "") + (r.stderr or "")
            mark = "." if ok else "F"
        except subprocess.TimeoutExpired:
            ok, out, mark = False, f"[timed out after {a.timeout}s]", "T"
            timed_out += 1
        except FileNotFoundError:
            print(f"error: command not found: {cmd[0]}", file=sys.stderr)
            return 2
        print(mark, end="", flush=True)
        if ok:
            passed += 1
        else:
            failed += 1
            first_fail = first_fail or out
            if a.stop_on_fail:
                break
    runs = passed + failed
    print(f"\n{failed} of {runs} runs failed ({100 * failed / runs:.0f}%)"
          + (f", {timed_out} timed out" if timed_out else "") + f" in {time.time() - t0:.1f}s")
    if first_fail:
        print("--- first failing run (last 15 lines) ---")
        print("\n".join(first_fail.splitlines()[-15:]))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
