#!/usr/bin/env python3
"""Worktrees and repro runs for break-it. Run from the repository root.

  trees.py plan [--base REF]
      Changed lines since the merge base (working tree and untracked files included), whether
      the change touches security-sensitive code, and the lenses to run.
  trees.py create --lenses inputs,callers,failures [--base REF]
      Snapshots the change (HEAD plus uncommitted and untracked files) as a commit, without
      touching your index or working tree, and makes one worktree per lens at that snapshot in
      the system temp folder. Dependency folders (node_modules, .venv, venv, vendor) are linked in.
  trees.py run --from TREE [--files F ...] [--at change|base] [--name NN-title] [--timeout S] -- CMD
      Makes a fresh worktree at the snapshot (or at the merge base), copies the repro files from
      TREE into it at the same paths, runs CMD there, prints the exit code and output, and
      removes the fresh tree. With --name, keeps the files, the command and the output as evidence.
  trees.py remove
      Removes the worktrees this script made (and nothing else), prunes git's list, and prints
      where the evidence is. Evidence stays until the temp folder is cleared.

State and evidence live in <temp>/break-it/<hash of the repo path>/, never in the repository.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LENSES = ("inputs", "callers", "failures", "security")
JUNK = re.compile(r"(^|/)(__pycache__|\.pytest_cache|\.DS_Store)(/|$)|\.py[co]$")
DEP_DIRS = ("node_modules", ".venv", "venv", "vendor", ".tox")
SMALL = 50
SECURITY = re.compile(
    r"auth|login|passw|token|secret|session|cookie|jwt|oauth|permission|role|"
    r"\bsql\b|query\(|execute\(|subprocess|os\.system|exec\(|eval\(|shell|spawn\(|"
    r"deserial|pickle|yaml\.load|upload|sanitiz|escape|redirect|cors|csrf|crypto|hash",
    re.IGNORECASE)


def git(repo: str, *args: str, env: dict | None = None, check: bool = True) -> str:
    out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                         env={**os.environ, **(env or {})})
    if check and out.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout


def repo_root() -> str:
    return os.path.realpath(git(".", "rev-parse", "--show-toplevel").strip())


def state_dir(repo: str) -> Path:
    key = hashlib.sha1(repo.encode()).hexdigest()[:12]
    d = Path(tempfile.gettempdir()).resolve() / "break-it" / key
    d.mkdir(parents=True, exist_ok=True)
    return d


def manifest_path(repo: str) -> Path:
    return state_dir(repo) / "manifest.json"


def load(repo: str) -> dict:
    p = manifest_path(repo)
    if not p.exists():
        sys.exit("no trees yet: run `trees.py create` first")
    return json.loads(p.read_text())


def save(repo: str, data: dict) -> None:
    manifest_path(repo).write_text(json.dumps(data, indent=1))


def default_base(repo: str) -> str:
    ref = git(repo, "symbolic-ref", "-q", "refs/remotes/origin/HEAD", check=False).strip()
    candidates = [ref] if ref else []
    candidates += ["origin/main", "origin/master", "main", "master"]
    for c in candidates:
        if c and git(repo, "rev-parse", "-q", "--verify", c + "^{commit}", check=False).strip():
            return c
    return "HEAD"


def merge_base(repo: str, base: str | None) -> str:
    base = base or default_base(repo)
    mb = git(repo, "merge-base", "HEAD", base, check=False).strip()
    return mb or git(repo, "rev-parse", "HEAD").strip()


def snapshot(repo: str) -> str:
    """A commit holding HEAD plus every uncommitted and untracked (not ignored) file."""
    head = git(repo, "rev-parse", "HEAD").strip()
    with tempfile.TemporaryDirectory() as d:
        env = {"GIT_INDEX_FILE": os.path.join(d, "index")}
        git(repo, "read-tree", head, env=env)
        git(repo, "add", "-A", ".", env=env)
        tree = git(repo, "write-tree", env=env).strip()
    if tree == git(repo, "rev-parse", "HEAD^{tree}").strip():
        return head
    env = {"GIT_AUTHOR_NAME": "break-it", "GIT_AUTHOR_EMAIL": "break-it@localhost",
           "GIT_COMMITTER_NAME": "break-it", "GIT_COMMITTER_EMAIL": "break-it@localhost"}
    return git(repo, "commit-tree", tree, "-p", head, "-m", "break-it snapshot", env=env).strip()


def changed(repo: str, mb: str, snap: str) -> tuple[int, list[str], str]:
    numstat = git(repo, "diff", "--numstat", mb, snap)
    lines, files = 0, []
    for row in numstat.splitlines():
        a, d, name = (row.split("\t") + ["", "", ""])[:3]
        if JUNK.search(name):
            continue
        lines += (int(a) if a.isdigit() else 0) + (int(d) if d.isdigit() else 0)
        files.append(name)
    added = "\n".join(l for l in git(repo, "diff", mb, snap).splitlines() if l.startswith("+"))
    return lines, files, added


def cmd_plan(args) -> int:
    repo = repo_root()
    mb = merge_base(repo, args.base)
    snap = snapshot(repo)
    lines, files, added = changed(repo, mb, snap)
    sensitive = bool(SECURITY.search(added) or any(SECURITY.search(f) for f in files))
    if lines == 0:
        lenses: list[str] = []
    elif lines < SMALL:
        lenses = ["inputs"]
    else:
        lenses = ["inputs", "callers", "failures"]
    if lines and sensitive:
        lenses.append("security")
    print(json.dumps({"base": mb, "changed_lines": lines, "files": files,
                      "security_sensitive": sensitive, "lenses": lenses,
                      "diff_command": f"git diff {mb[:12]} HEAD"}, indent=1))
    return 0


def link_deps(repo: str, tree: str) -> None:
    for name in DEP_DIRS:
        src = os.path.join(repo, name)
        dst = os.path.join(tree, name)
        if os.path.isdir(src) and not os.path.lexists(dst):
            os.symlink(src, dst)


def add_tree(repo: str, path: Path, commit: str) -> None:
    git(repo, "worktree", "add", "-q", "--detach", str(path), commit)
    link_deps(repo, str(path))


def drop_tree(repo: str, path: Path, root: Path) -> None:
    """Remove a tree this script made. Refuses anything outside its own state folder."""
    path = path.resolve()
    if root.resolve() not in path.parents:
        raise SystemExit(f"refusing to remove {path}: not made by break-it")
    shutil.rmtree(path, ignore_errors=True)
    git(repo, "worktree", "prune")


def cmd_create(args) -> int:
    repo = repo_root()
    lenses = [l.strip() for l in args.lenses.split(",") if l.strip()]
    bad = [l for l in lenses if l not in LENSES]
    if bad or not lenses:
        sys.exit(f"unknown lens {bad}; choose from {', '.join(LENSES)}")
    root = state_dir(repo)
    if manifest_path(repo).exists():
        old = json.loads(manifest_path(repo).read_text())
        for p in old.get("trees", {}).values():
            drop_tree(repo, Path(p), root)
    mb = merge_base(repo, args.base)
    snap = snapshot(repo)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    trees = {}
    for lens in lenses:
        path = root / f"{stamp}-{lens}"
        add_tree(repo, path, snap)
        trees[lens] = str(path)
    data = {"repo": repo, "base": mb, "snapshot": snap, "stamp": stamp, "trees": trees,
            "evidence": str(root / "evidence" / stamp), "runs": []}
    save(repo, data)
    print(json.dumps({"snapshot": snap, "base": mb, "trees": trees,
                      "diff_command": f"git diff {mb} HEAD"}, indent=1))
    return 0


def cmd_run(args) -> int:
    repo = repo_root()
    data = load(repo)
    root = state_dir(repo)
    cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else args.cmd
    if not cmd:
        sys.exit("give the command after --")
    src = Path(args.from_tree).resolve() if args.from_tree else None
    commit = data["base"] if args.at == "base" else data["snapshot"]
    fresh = root / f"verify-{os.getpid()}-{int(time.time() * 1000)}"
    add_tree(repo, fresh, commit)
    try:
        for f in args.files or []:
            if src is None:
                sys.exit("--files needs --from")
            rel = os.path.relpath(os.path.join(src, f), src) if os.path.isabs(f) else f
            if rel.startswith(".."):
                sys.exit(f"{f} is outside the tree it came from")
            dst = fresh / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / rel, dst)
        argv = ["bash", "-c", cmd[0]] if len(cmd) == 1 else cmd
        start = time.time()
        try:
            out = subprocess.run(argv, cwd=fresh, capture_output=True, text=True, timeout=args.timeout)
            code, output = out.returncode, out.stdout + out.stderr
        except subprocess.TimeoutExpired as exc:
            code = "timeout"
            output = ((exc.stdout or b"").decode(errors="replace") if isinstance(exc.stdout, bytes)
                      else (exc.stdout or "")) + f"\n[timed out after {args.timeout}s]"
        took = time.time() - start
        output = output.replace(str(fresh), "<tree>")
    finally:
        drop_tree(repo, fresh, root)
    shown = output.splitlines()[-60:]
    print(f"exit: {code}   at: {args.at}   time: {took:.1f}s")
    print("\n".join(shown))
    run = {"name": args.name, "at": args.at, "cmd": " ".join(cmd), "exit": code,
           "files": args.files or []}
    data["runs"].append(run)
    save(repo, data)
    if args.name:
        ev = Path(data["evidence"]) / args.name
        ev.mkdir(parents=True, exist_ok=True)
        for f in args.files or []:
            (ev / Path(f).name).write_bytes((src / f).read_bytes())
        (ev / f"output-{args.at}.txt").write_text(f"$ {' '.join(cmd)}\nexit: {code}\n\n{output}")
        (ev / "command.txt").write_text(" ".join(cmd) + "\n")
        print(f"evidence: {ev}")
    return 0


def cmd_remove(_args) -> int:
    repo = repo_root()
    p = manifest_path(repo)
    if not p.exists():
        print("nothing to remove")
        return 0
    data = json.loads(p.read_text())
    root = state_dir(repo)
    for path in data.get("trees", {}).values():
        drop_tree(repo, Path(path), root)
    p.unlink()
    ev = Path(data.get("evidence", ""))
    print(f"removed {len(data.get('trees', {}))} trees; evidence: "
          f"{ev if ev.exists() else 'none kept'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Worktrees and repro runs for break-it.")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan"); p.add_argument("--base"); p.set_defaults(fn=cmd_plan)
    p = sub.add_parser("create"); p.add_argument("--lenses", required=True); p.add_argument("--base")
    p.set_defaults(fn=cmd_create)
    p = sub.add_parser("run")
    p.add_argument("--from", dest="from_tree")
    p.add_argument("--files", nargs="*")
    p.add_argument("--at", choices=["change", "base"], default="change")
    p.add_argument("--name")
    p.add_argument("--timeout", type=int, default=120)
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("remove"); p.set_defaults(fn=cmd_remove)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
