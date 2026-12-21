#!/usr/bin/env python3
"""Check a folder of work orders and print what can be worked on now.

Usage:
  python3 order_graph.py <folder> [--brief <brief.md>] [--write-index] [--json]

Reads the front matter of every `NN-*.md` file in <folder> (see
references/work-order-template.md) and reports:
  errors    duplicate ids, unknown or circular `depends_on`, missing `files` or `verify`,
            a brief acceptance test no work order covers, an acceptance id the brief lacks
  warnings  two work orders that touch the same files with no order between them,
            an acceptance test claimed by more than one work order, a feature work order
            with no acceptance test
  plan      the frontier (not done, every dependency done), the longest remaining chain,
            and the widest set of frontier orders whose files do not overlap

--write-index writes <folder>/index.md: a table, a Mermaid graph and the plan.
Exit code 1 when there are errors, else 0. Standard library only.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

ORDER_FILE = re.compile(r"^\d{2,3}-.+\.md$")
AT_ID = re.compile(r"\*\*(AT\d+)\*\*")
STRUCTURAL = {"prefactor", "expand", "migrate", "contract", "integrate"}
WILD = re.compile(r"[*?\[]")


def norm_id(value: str) -> str:
    value = str(value).strip().strip("'\"").lstrip("#")
    return value.zfill(2) if value.isdigit() else value


def parse_front_matter(text: str) -> dict[str, object]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    data: dict[str, object] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return data
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        value = re.sub(r"\s+#.*$", "", value).strip()
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            data[key.strip()] = [v.strip().strip("'\"") for v in inner.split(",") if v.strip()] if inner else []
        else:
            data[key.strip()] = value.strip("'\"")
    return {}  # no closing marker


def load(folder: Path) -> tuple[dict[str, dict], list[str]]:
    orders: dict[str, dict] = {}
    errors: list[str] = []
    for path in sorted(folder.iterdir()):
        if not ORDER_FILE.match(path.name):
            continue
        meta = parse_front_matter(path.read_text(encoding="utf-8"))
        if not meta:
            errors.append(f"{path.name}: no front matter")
            continue
        oid = norm_id(meta.get("id") or path.name.split("-", 1)[0])
        if oid in orders:
            errors.append(f"{path.name}: id {oid} is also used by {orders[oid]['file']}")
            continue
        as_list = lambda k: [str(v) for v in meta.get(k, [])] if isinstance(meta.get(k, []), list) else [str(meta[k])]
        orders[oid] = {
            "id": oid,
            "file": path.name,
            "title": str(meta.get("title", path.stem)),
            "kind": str(meta.get("kind", "feature")),
            "status": str(meta.get("status", "todo")),
            "depends_on": [norm_id(d) for d in as_list("depends_on")],
            "files": as_list("files"),
            "acceptance": as_list("acceptance"),
            "verify": str(meta.get("verify", "")).strip(),
        }
    return orders, errors


def globs_overlap(a: str, b: str) -> bool:
    """True when some path could match both. Errs towards yes (`*` here also crosses `/`)."""
    a, b = a.strip().removeprefix("./"), b.strip().removeprefix("./")
    wild_a, wild_b = bool(WILD.search(a)), bool(WILD.search(b))
    if not wild_a and not wild_b:
        return a == b or a.startswith(b.rstrip("/") + "/") or b.startswith(a.rstrip("/") + "/")
    if wild_a != wild_b:
        literal, pattern = (b, a) if wild_a else (a, b)
        return fnmatch.fnmatch(literal, pattern)
    pa, pb = WILD.split(a, 1)[0], WILD.split(b, 1)[0]
    return pa.startswith(pb) or pb.startswith(pa)


def files_overlap(x: dict, y: dict) -> list[str]:
    return sorted({f"{f} / {g}" if f != g else f for f in x["files"] for g in y["files"] if globs_overlap(f, g)})


def find_cycle(orders: dict[str, dict]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(n: str) -> list[str] | None:
        state[n] = 1
        stack.append(n)
        for d in orders[n]["depends_on"]:
            if d not in orders:
                continue
            if state.get(d) == 1:
                return stack[stack.index(d):] + [d]
            if d not in state:
                found = visit(d)
                if found:
                    return found
        stack.pop()
        state[n] = 2
        return None

    for n in sorted(orders):
        if n not in state:
            found = visit(n)
            if found:
                return found
    return None


def ancestors(orders: dict[str, dict], n: str) -> set[str]:
    seen: set[str] = set()
    todo = list(orders[n]["depends_on"])
    while todo:
        d = todo.pop()
        if d in orders and d not in seen:
            seen.add(d)
            todo.extend(orders[d]["depends_on"])
    return seen


def brief_tests(brief: Path) -> list[str]:
    return list(dict.fromkeys(AT_ID.findall(brief.read_text(encoding="utf-8"))))


def check(orders: dict[str, dict], tests: list[str] | None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    for o in orders.values():
        for d in o["depends_on"]:
            if d not in orders:
                errors.append(f"{o['id']} depends on {d}, which does not exist")
        if not o["files"]:
            errors.append(f"{o['id']} lists no files")
        if not o["verify"]:
            errors.append(f"{o['id']} has no verify command")
        if not o["acceptance"] and o["kind"] not in STRUCTURAL:
            warnings.append(f"{o['id']} is a feature work order with no acceptance test")
    cycle = find_cycle(orders)
    if cycle:
        errors.append("circular dependency: " + " -> ".join(cycle))
    ids = sorted(orders)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            shared = files_overlap(orders[a], orders[b])
            if shared and not cycle and a not in ancestors(orders, b) and b not in ancestors(orders, a):
                warnings.append(f"{a} and {b} both touch {', '.join(shared)} with no order between them: "
                                "add a dependency or split the files")
    if tests is not None:
        claimed: dict[str, list[str]] = {}
        for o in orders.values():
            for t in o["acceptance"]:
                if t not in tests:
                    errors.append(f"{o['id']} claims {t}, which the brief does not have")
                claimed.setdefault(t, []).append(o["id"])
        for t in tests:
            owners = claimed.get(t, [])
            if not owners:
                errors.append(f"{t} is covered by no work order")
            elif len(owners) > 1:
                warnings.append(f"{t} is claimed by {', '.join(sorted(owners))}: give it to one")
    return errors, warnings


def plan(orders: dict[str, dict]) -> dict[str, object]:
    open_ids = [n for n in sorted(orders) if orders[n]["status"] != "done"]
    frontier = [n for n in open_ids
                if all(orders.get(d, {}).get("status") == "done" for d in orders[n]["depends_on"])]
    memo: dict[str, list[str]] = {}

    def longest(n: str) -> list[str]:
        if n not in memo:
            deps = [d for d in orders[n]["depends_on"] if d in orders and orders[d]["status"] != "done"]
            best = max((longest(d) for d in deps), key=len, default=[])
            memo[n] = best + [n]
        return memo[n]

    critical = max((longest(n) for n in open_ids), key=len, default=[])
    width: list[str] = []
    for n in frontier:
        if all(not files_overlap(orders[n], orders[m]) for m in width):
            width.append(n)
    return {"frontier": frontier, "critical_path": critical, "parallel_now": width}


def index_md(orders: dict[str, dict], p: dict[str, object], tests: list[str] | None) -> str:
    out = ["# Work orders", "", "| # | Title | Kind | Status | Depends on | Acceptance | Verify |",
           "|---|---|---|---|---|---|---|"]
    for n in sorted(orders):
        o = orders[n]
        out.append(f"| [{n}]({o['file']}) | {o['title']} | {o['kind']} | {o['status']} | "
                   f"{', '.join(o['depends_on']) or '-'} | {', '.join(o['acceptance']) or '-'} | `{o['verify']}` |")
    out += ["", "```mermaid", "flowchart LR"]
    for n in sorted(orders):
        label = orders[n]["title"].replace('"', "'")
        out.append(f'  W{n}["{n} {label}"]')
        if orders[n]["status"] == "done":
            out.append(f"  class W{n} done")
    for n in sorted(orders):
        for d in orders[n]["depends_on"]:
            if d in orders:
                out.append(f"  W{d} --> W{n}")
    out += ["  classDef done fill:#d1fae5,stroke:#15803d", "```", "",
            f"**Can start now:** {', '.join(p['frontier']) or 'nothing'}  ",
            f"**At the same time without touching the same files:** {', '.join(p['parallel_now']) or '-'}  ",
            f"**Longest remaining chain:** {' -> '.join(p['critical_path']) or '-'}"]
    if tests is not None:
        out += ["", "| Acceptance test | Work order |", "|---|---|"]
        for t in tests:
            owners = [n for n in sorted(orders) if t in orders[n]["acceptance"]]
            out.append(f"| {t} | {', '.join(owners) or 'NONE'} |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--brief", type=Path)
    ap.add_argument("--write-index", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not args.folder.is_dir():
        print(f"not a folder: {args.folder}", file=sys.stderr)
        return 2
    orders, errors = load(args.folder)
    tests = brief_tests(args.brief) if args.brief else None
    more_errors, warnings = check(orders, tests)
    errors += more_errors
    p = plan(orders) if not any(e.startswith("circular") for e in errors) else {
        "frontier": [], "critical_path": [], "parallel_now": []}
    if args.write_index and orders:
        (args.folder / "index.md").write_text(index_md(orders, p, tests), encoding="utf-8")
    if args.json:
        print(json.dumps({"orders": len(orders), "errors": errors, "warnings": warnings, **p}, indent=2))
    else:
        print(f"{len(orders)} work order(s)")
        for e in errors:
            print(f"ERROR   {e}")
        for w in warnings:
            print(f"WARNING {w}")
        print(f"Can start now: {', '.join(p['frontier']) or 'nothing'}")
        print(f"Together, no shared files: {', '.join(p['parallel_now']) or '-'}")
        print(f"Longest remaining chain: {' -> '.join(p['critical_path']) or '-'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
