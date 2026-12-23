#!/usr/bin/env python3
"""Throwaway code in its own copy of the repository, with the answer it gave.

  prove_idea.py start <slug> --kind works|logic|look --question "..." --rule "..." [--with-changes] [--new-packages]
  prove_idea.py run <slug> -- <command>       run something in the copy and keep its result
  prove_idea.py finish <slug> --answer yes|no|unclear --because "..." --not-shown "..."
  prove_idea.py note <slug>                   write docs/findings/<slug>.md in the project (after a yes)
  prove_idea.py list                          copies still open, and saved branches

The copy is a git worktree in the system temp folder. `finish` saves it as one commit on the local
branch idea/<slug> and removes the copy. Nothing is pushed, merged or checked out, no git hook runs,
and the project's own files are compared before and after. Standard library only.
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

DEPS = ("node_modules", ".venv", "venv", "vendor")
LOCKS = ("node_modules/.package-lock.json", "node_modules/.modules.yaml", "node_modules/.yarn-integrity")
KEEP_OUTPUT = 4000
ANSWERS = {"yes": "Yes", "no": "No", "unclear": "Not settled"}


def die(message: str) -> None:
    print(f"prove-idea: {message}", file=sys.stderr)
    sys.exit(2)


def git(repo, *args: str, env: dict | None = None, check: bool = True) -> str:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env={**os.environ, **(env or {})})
    if check and p.returncode:
        die(f"git {' '.join(args[:2])} failed: {p.stderr.strip()}")
    return p.stdout


def repo_root() -> Path:
    p = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if p.returncode:
        die("not a git repository. Work in a new folder under the system temp folder instead, and keep the answer in the chat.")
    root = Path(p.stdout.strip()).resolve()
    if not git(root, "rev-parse", "-q", "--verify", "HEAD", check=False).strip():
        die("this repository has no commit yet, so it cannot be copied. Work in a folder under the system temp folder instead.")
    return root


def state_dir(root: Path) -> Path:
    # Copies share one git folder with the project, so key on that: the script works from both.
    common = Path(git(root, "rev-parse", "--git-common-dir").strip())
    common = (common if common.is_absolute() else root / common).resolve()
    return Path(tempfile.gettempdir()).resolve() / "prove-idea" / hashlib.sha1(str(common).encode()).hexdigest()[:12]


def load(root: Path, slug: str) -> dict:
    p = state_dir(root) / f"{slug}.json"
    if not p.is_file():
        die(f"no idea called {slug!r} here. `list` shows them.")
    return json.loads(p.read_text())


def save(root: Path, d: dict) -> None:
    p = state_dir(root) / f"{d['slug']}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=1))


def tree_of(repo: Path, parent: str, skip: tuple = ()) -> str:
    """The tree of every file in `repo` that git does not ignore, without touching its index."""
    with tempfile.TemporaryDirectory() as t:
        env = {"GIT_INDEX_FILE": os.path.join(t, "index")}
        # git refuses to leave out a path that is ignored already, so name only the others.
        skip = tuple(s for s in skip if subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", s]).returncode)
        git(repo, "read-tree", parent, env=env)
        git(repo, "add", "-A", "--", ".", *[f":(exclude,top){s}" for s in skip], env=env)
        return git(repo, "write-tree", env=env).strip()


def fingerprint(project: Path) -> dict:
    """What must be the same afterwards: branch, index, files, and what the packages folder holds."""
    out = {"files": tree_of(project, "HEAD"), "status": git(project, "status", "--porcelain=v1", "--branch")}
    for lock in LOCKS:
        p = project / lock
        out[lock] = hashlib.sha1(p.read_bytes()).hexdigest() if p.is_file() else ""
    return out


def clone_folder(src: Path, dst: Path) -> bool:
    """A copy that shares disk blocks until one side changes: fast, and safe to install into."""
    cmd = ["cp", "-c", "-R", str(src), str(dst)] if sys.platform == "darwin" else ["cp", "--reflink=always", "-R", str(src), str(dst)]
    ok = subprocess.run(cmd, capture_output=True).returncode == 0
    if not ok:
        shutil.rmtree(dst, ignore_errors=True)
    return ok


def cmd_start(a) -> int:
    root = repo_root()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,49}", a.slug):
        die("the slug must be 2 to 50 of: a-z, 0-9 and -")
    branch = f"idea/{a.slug}"
    if (state_dir(root) / f"{a.slug}.json").exists() and json.loads((state_dir(root) / f"{a.slug}.json").read_text()).get("open"):
        die(f"{a.slug} is already open at {load(root, a.slug)['copy']}. Continue there or finish it.")
    if git(root, "rev-parse", "-q", "--verify", f"refs/heads/{branch}", check=False).strip():
        die(f"the branch {branch} exists from an earlier idea. Read it, or use another slug.")
    head = git(root, "rev-parse", "HEAD").strip()
    dirty = [l[3:] for l in git(root, "status", "--porcelain=v1", "-uall").splitlines()]
    base = head
    if a.with_changes and dirty:
        base = commit(root, tree_of(root, head), head, "the project's uncommitted changes, copied")
    before = fingerprint(root)
    copy = state_dir(root) / a.slug
    if copy.exists():
        die(f"{copy} is in the way and was not made by an open idea. Look at it first.")
    copy.parent.mkdir(parents=True, exist_ok=True)
    git(root, "worktree", "add", "-q", "--detach", str(copy), base)
    notes = []
    for name in DEPS:
        src = root / name
        if not src.is_dir() or (copy / name).exists():
            continue
        if not a.new_packages:
            os.symlink(src, copy / name)
            notes.append(f"{name}: shared with the project, so install nothing here (start with --new-packages for that)")
        elif name == "node_modules" and clone_folder(src, copy / name):
            notes.append("node_modules: a separate copy, safe to install into")
        elif name in (".venv", "venv"):
            notes.append(f"{name}: not copied. Make a new one in the copy (python3 -m venv .venv) and install there")
        else:
            notes.append(f"{name}: not copied. Install the packages in the copy")
    if dirty and not a.with_changes:
        notes.append(f"{len(dirty)} uncommitted file(s) of the project are not in the copy (--with-changes includes them)")
    save(root, {"slug": a.slug, "kind": a.kind, "question": a.question, "rule": a.rule, "project": str(root), "copy": str(copy),
                "base": base, "head": head, "before": before, "started": time.time(), "open": True, "runs": []})
    print(f"question: {a.question}\ndecides:  {a.rule}\ncopy:     {copy}")
    for n in notes:
        print(f"  - {n}")
    return 0


def open_idea(slug: str) -> tuple:
    root = repo_root()
    d = load(root, slug)
    if not d.get("open"):
        die(f"{slug} is finished; its code is on the branch idea/{slug}")
    return root, d


def cmd_run(a) -> int:
    root, d = open_idea(a.slug)
    if not a.command:
        die("nothing to run: put the command after --")
    # One argument is a shell line; several are a command and its arguments.
    shell = len(a.command) == 1
    shown = a.command[0] if shell else " ".join(a.command)
    t = time.time()
    try:
        p = subprocess.run(a.command[0] if shell else a.command, shell=shell, cwd=d["copy"], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors="replace", timeout=a.timeout)
        code, out = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        got = e.stdout or ""
        code, out = 124, (got if isinstance(got, str) else got.decode(errors="replace")) + f"\n[stopped after {a.timeout}s]"
    except FileNotFoundError:
        code, out = 127, f"{a.command[0]}: not found"
    secs = round(time.time() - t, 2)
    clean = re.sub(r"(?:(?<=^)|(?<=[\s;&|(]))[A-Za-z_]\w*=(?:'[^']*'|\"[^\"]*\"|\S*)\s+", "", shown)  # no VAR=secret
    d["runs"].append({"cmd": clean[:300], "exit": code, "secs": secs, "out": out[-KEEP_OUTPUT:]})
    save(root, d)
    sys.stdout.write(out if out.endswith("\n") or not out else out + "\n")
    print(f"[run {len(d['runs'])}: exit {code}, {secs}s]")
    return code


def commit(repo: Path, tree: str, parent: str, message: str) -> str:
    who = {f"GIT_{r}_{k}": v for r in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "prove-idea"), ("EMAIL", "prove-idea@localhost"))}
    return git(repo, "commit-tree", tree, "-p", parent, "-m", message, env=who).strip()


def finding(d: dict) -> str:
    fence = "```"
    lines = [f"# {d['question']}", "",
             f"**Answer: {ANSWERS[d['answer']]}.** {d['because']}", "",
             f"- **Decided by:** {d['rule']}",
             f"- **Not shown:** {d.get('not_shown') or 'nothing was noted'}",
             f"- **Date:** {dt.date.today().isoformat()}, tried on commit `{d['head'][:10]}`",
             f"- **Throwaway code:** local branch `idea/{d['slug']}`. Do not merge it: build the real thing from this answer.", ""]
    shown = [r for r in d["runs"] if r["out"].strip()][-3:]
    if shown:
        lines += ["## What was run", ""]
        for r in shown:
            tail = "\n".join(r["out"].strip().splitlines()[-15:]).replace(fence, "'''")
            lines += [f"`{r['cmd']}` (exit {r['exit']}, {r['secs']}s)", "", fence + "text", tail, fence, ""]
    elif d["kind"] == "works":
        lines += ["Nothing was run through the script, so this answer rests on reading alone.", ""]
    return "\n".join(lines)


def cmd_finish(a) -> int:
    root, d = open_idea(a.slug)
    copy, project = Path(d["copy"]), Path(d["project"])
    if d["kind"] == "works" and a.answer != "unclear" and not d["runs"]:
        die("a \"will it work\" question needs at least one run: prove_idea.py run <slug> -- <command>. Without one the answer is unclear.")
    if state_dir(root) not in copy.parents:
        die(f"refusing to touch {copy}: not made by this script")
    d.update(answer=a.answer, because=a.because.strip(), not_shown=a.not_shown.strip())
    text = finding(d)
    (copy / "FINDING.md").write_text(text)
    made = commit(copy, tree_of(copy, d["base"], DEPS), d["base"], f"idea: {d['question']}\n\nThrowaway code. Answer: {d['answer']}.")
    git(project, "update-ref", f"refs/heads/idea/{d['slug']}", made, "")
    for name in DEPS:
        if (copy / name).is_symlink():
            (copy / name).unlink()  # the link, never what it points to
    shutil.rmtree(copy, ignore_errors=True)
    git(project, "worktree", "prune")
    after, before = fingerprint(project), d["before"]
    d["open"] = False
    save(root, d)
    print(text)
    print(f"saved on the local branch idea/{d['slug']}; the copy is removed.")
    changed = [k for k in before if before[k] != after.get(k)]
    if not changed:
        print("your project: the same files, branch and packages as before.")
    elif any(k.startswith("node_modules") for k in changed):
        print("WARNING: the project's own node_modules changed since the start. Tell the user; reinstalling from the lock file restores it.")
    else:
        print("note: files in the project changed since the start, by you or by someone else.")
    return 0


def cmd_note(a) -> int:
    root = repo_root()
    d = load(root, a.slug)
    if d.get("open") or "answer" not in d:
        die(f"{a.slug} has no answer yet: finish it first")
    p = Path(d["project"]) / "docs" / "findings" / f"{a.slug}.md"
    if p.exists():
        die(f"{p} exists and is not overwritten")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(finding(d))
    print(f"wrote {p.relative_to(d['project'])}")
    return 0


def cmd_list(_a) -> int:
    root = repo_root()
    found = sorted(state_dir(root).glob("*.json")) if state_dir(root).is_dir() else []
    ideas = [json.loads(p.read_text()) for p in found]
    for d in ideas:
        if d.get("open"):
            print(f"open   {d['slug']}: {d['question']}\n       {d['copy']}")
    for b in git(root, "for-each-ref", "--format=%(refname:short)  %(contents:subject)", "refs/heads/idea/").splitlines():
        print(f"saved  {b}")
    if not ideas and not git(root, "for-each-ref", "refs/heads/idea/").strip():
        print("no ideas here yet")
    return 0


def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if "--" in argv:
        i = argv.index("--")
        argv, command = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(prog="prove_idea.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start"); p.add_argument("slug"); p.set_defaults(fn=cmd_start)
    p.add_argument("--kind", required=True, choices=("works", "logic", "look"))
    p.add_argument("--question", required=True); p.add_argument("--rule", required=True)
    p.add_argument("--with-changes", action="store_true"); p.add_argument("--new-packages", action="store_true")
    p = sub.add_parser("run"); p.add_argument("slug"); p.add_argument("--timeout", type=int, default=300); p.set_defaults(fn=cmd_run)
    p = sub.add_parser("finish"); p.add_argument("slug"); p.set_defaults(fn=cmd_finish)
    p.add_argument("--answer", required=True, choices=tuple(ANSWERS)); p.add_argument("--because", required=True)
    p.add_argument("--not-shown", required=True)  # the note must carry the limits, or the design trusts it too far
    p = sub.add_parser("note"); p.add_argument("slug"); p.set_defaults(fn=cmd_note)
    p = sub.add_parser("list"); p.set_defaults(fn=cmd_list)
    a = ap.parse_args(argv)
    a.command = command
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
