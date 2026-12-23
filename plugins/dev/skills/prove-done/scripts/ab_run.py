#!/usr/bin/env python3
"""Is B faster than A? Runs both commands in turns and says so only when the runs show it.

  ab_run.py run --a "<old command>" --b "<new command>" [--runs 7] [--cwd-a DIR] [--cwd-b DIR]
                [--warmup 1] [--timeout 120]

A is the old side, B the new one. The order alternates (A B, B A, A B ...), so a machine that slows
down or warms up hits both sides alike. The last line is the verdict:

  ab_run: FASTER | SLOWER | NO DIFFERENCE | INCONCLUSIVE

INCONCLUSIVE: a run failed or timed out, or fewer than 5 runs a side. NO DIFFERENCE: the gap can be
chance (rank-sum test, p >= 0.05) or is under 2%. The commands are run as typed, in a shell.
Exit code: 0 for the first three verdicts, 3 for INCONCLUSIVE, 2 for wrong usage. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import os
import signal
import statistics
import subprocess
import sys
import time

MIN_RUNS = 5
FLOOR = 0.02  # a smaller gap is not worth a claim
SHORT = 0.05  # seconds; below this, starting the process is most of the time


def once(command: str, cwd: str | None, timeout: float) -> dict:
    """One timed run: seconds, whether it succeeded, a fingerprint of what it printed."""
    start = time.perf_counter()
    p = subprocess.Popen(command, shell=True, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout)
        why = "" if p.returncode == 0 else f"exit code {p.returncode}"
    except BaseException as exc:
        try:
            os.killpg(p.pid, signal.SIGKILL)  # the command and whatever it started
        except OSError:
            pass
        out, err = p.communicate()
        if not isinstance(exc, subprocess.TimeoutExpired):
            raise
        why = f"no end after {timeout:g} s"
    seconds = time.perf_counter() - start
    last = (err or out).decode(errors="replace").strip().splitlines()[-1:] if why else []
    return {"s": seconds, "why": why + (f": {last[0][:140]}" if last else ""), "size": len(out),
            "hash": hashlib.sha256(out).hexdigest()}


def p_value(a: list[float], b: list[float]) -> float:
    """Two-sided rank-sum test: the chance of a gap like this when both sides are equally fast."""
    n, m = len(a), len(b)
    u = sum((x > y) + 0.5 * (x == y) for x in a for y in b)
    u = min(u, n * m - u)
    if n * m > 400 or len(set(a + b)) < n + m:
        sd = math.sqrt(n * m * (n + m + 1) / 12)
        return min(1.0, math.erfc(max(0.0, abs(u - n * m / 2) - 0.5) / sd / math.sqrt(2)))
    # Exact: count the orderings with a smaller or equal u.
    ways = {(0, 0): {0: 1}}
    for i in range(n + 1):
        for j in range(m + 1):
            if i or j:
                here: dict[int, int] = {}
                for (pi, pj, add) in ((i - 1, j, j), (i, j - 1, 0)):
                    for k, v in ways.get((pi, pj), {}).items() if pi >= 0 and pj >= 0 else ():
                        here[k + add] = here.get(k + add, 0) + v
                ways[(i, j)] = here
    counts = ways[(n, m)]
    return min(1.0, 2 * sum(v for k, v in counts.items() if k <= u) / sum(counts.values()))


def verdict(a: list[dict], b: list[dict]) -> tuple[str, str]:
    failed = [(side, r["why"]) for side, rs in (("A", a), ("B", b)) for r in rs if r["why"]]
    if failed:
        return "INCONCLUSIVE", f"{len(failed)} run(s) failed, first on side {failed[0][0]}: {failed[0][1]}"
    if min(len(a), len(b)) < MIN_RUNS:
        return "INCONCLUSIVE", f"{min(len(a), len(b))} run(s) a side, at least {MIN_RUNS} are needed"
    old, new = [r["s"] for r in a], [r["s"] for r in b]
    ma, mb = statistics.median(old), statistics.median(new)
    p, gap = p_value(old, new), (mb - ma) / ma
    if p >= 0.05:
        return "NO DIFFERENCE", f"the gap of {gap:+.1%} can be chance (p = {p:.2f})"
    if abs(gap) < FLOOR:
        return "NO DIFFERENCE", f"the gap of {gap:+.1%} is under {FLOOR:.0%}"
    words = f"B takes {abs(gap):.0%} {'less' if gap < 0 else 'more'} time ({ma / mb:.2f}x the speed of A, p = {p:.3f})"
    return ("FASTER" if gap < 0 else "SLOWER"), words


def fmt(s: float) -> str:
    return f"{s * 1000:.0f} ms" if s < 1 else f"{s:.2f} s"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True).add_parser("run")
    sp.add_argument("--a", required=True, help="the old side")
    sp.add_argument("--b", required=True, help="the new side")
    sp.add_argument("--cwd-a")
    sp.add_argument("--cwd-b")
    sp.add_argument("--runs", type=int, default=7)
    sp.add_argument("--warmup", type=int, default=1, help="runs a side that are not counted")
    sp.add_argument("--timeout", type=float, default=120, help="seconds for one run")
    a = ap.parse_args(argv)
    if a.runs < 1 or a.warmup < 0:
        ap.error("--runs must be 1 or more, --warmup 0 or more")
    for d in (a.cwd_a, a.cwd_b):
        if d and not os.path.isdir(d):
            ap.error(f"no such folder: {d}")
    if a.a == a.b and os.path.realpath(a.cwd_a or ".") == os.path.realpath(a.cwd_b or "."):
        ap.error("A and B are the same command in the same folder: there is nothing to compare")
    sides = {"A": (a.a, a.cwd_a), "B": (a.b, a.cwd_b)}
    kept: dict[str, list[dict]] = {"A": [], "B": []}
    began = time.perf_counter()
    for i in range(a.warmup + a.runs):
        for side in ("AB" if i % 2 == 0 else "BA"):
            r = once(*sides[side], a.timeout)
            if i >= a.warmup or r["why"]:
                kept[side].append(r)
        if any(r["why"] for rs in kept.values() for r in rs):
            break  # no verdict is possible any more
        if i == 0:
            print(f"about {fmt((time.perf_counter() - began) * (a.warmup + a.runs))} in all", file=sys.stderr)
    for side, (command, cwd) in sides.items():
        ok = [r["s"] for r in kept[side] if not r["why"]]
        times = f"median {fmt(statistics.median(ok))}, range {fmt(min(ok))} to {fmt(max(ok))}" if ok else "no good run"
        print(f"{side}: {command}" + (f"  (in {cwd})" if cwd else ""))
        print(f"   {len(kept[side])} runs, {len(kept[side]) - len(ok)} failed, {times}")
    prints = {side: {r["hash"] for r in rs if not r["why"]} for side, rs in kept.items()}
    if all(prints.values()):
        size = {s: kept[s][0]["size"] for s in "AB"}
        if prints["A"] == prints["B"] and len(prints["A"]) == 1:
            print("output: the same on both sides" + (" (both print nothing: check that the work was done)" if not size["A"] else ""))
        else:
            print(f"output: differs (A {size['A']} bytes, B {size['B']} bytes). Check that B did the same work.")
        if min(statistics.median(r["s"] for r in rs) for rs in kept.values()) < SHORT:
            print("note: under 50 ms a run, starting the process is most of the time. Repeat the work inside the command.")
    word, why = verdict(kept["A"], kept["B"])
    print(why)
    print(f"ab_run: {word}")
    return 3 if word == "INCONCLUSIVE" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
