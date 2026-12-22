#!/usr/bin/env python3
"""Find the test that leaves state behind and makes another test fail when they run together.

  find_polluter.py --target T --cmd "pytest -p no:randomly -q {tests}" [--candidates A B ...]
                   [--candidates-file list.txt] [--timeout 300]

{tests} in the command is replaced by the tests to run, in order, separated by spaces. The target
must pass on its own and fail after some candidate. The search halves the candidate list each
round (one polluter assumed), then confirms the pair, so it needs about log2(N) + 2 runs.
Exit 0 and prints the polluter when found; 1 when the target fails alone or no single candidate
makes it fail; 2 on a usage error. Standard library only.
"""
from __future__ import annotations

import argparse
import shlex
import subprocess
import sys


def runner(template: str, timeout: int):
    def run(tests: list[str]) -> bool:
        cmd = template.replace("{tests}", " ".join(shlex.quote(t) for t in tests))
        try:
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False
        return r.returncode == 0
    return run


def search(candidates: list[str], target: str, passes) -> tuple[str | None, list[str]]:
    """Returns (polluter or None, a log of the runs made)."""
    log = []

    def check(group):
        ok = passes(group + [target])
        log.append(f"{'pass' if ok else 'FAIL'}: {len(group)} candidate(s) then the target")
        return ok

    if not passes([target]):
        log.append("FAIL: the target alone")
        return None, log
    log.append("pass: the target alone")
    pool = [c for c in candidates if c != target]
    if not pool or check(pool):
        return None, log
    while len(pool) > 1:
        half = pool[: len(pool) // 2]
        pool = pool[len(pool) // 2:] if check(half) else half
    return (pool[0], log) if not check(pool) else (None, log)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--target", required=True)
    ap.add_argument("--cmd", required=True, help='command with {tests}, e.g. "pytest -q {tests}"')
    ap.add_argument("--candidates", nargs="*", default=[])
    ap.add_argument("--candidates-file")
    ap.add_argument("--timeout", type=int, default=300)
    a = ap.parse_args(argv)
    if "{tests}" not in a.cmd:
        print("error: --cmd must contain {tests}", file=sys.stderr)
        return 2
    cands = list(a.candidates)
    if a.candidates_file:
        cands += [l.strip() for l in open(a.candidates_file) if l.strip() and not l.startswith("#")]
    if not cands:
        print("error: give --candidates or --candidates-file (the tests that run before the target)", file=sys.stderr)
        return 2
    polluter, log = search(cands, a.target, runner(a.cmd, a.timeout))
    print("\n".join(log))
    if polluter:
        print(f"\nPOLLUTER: {polluter}\n(the target passes alone and fails when run right after it)")
        return 0
    if log and log[0].startswith("FAIL"):
        print("\nThe target fails on its own: this is not pollution, debug it directly.")
    else:
        print("\nNo single candidate makes the target fail. The cause may need two tests together, "
              "test order, or something outside the tests (time, network, files).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
