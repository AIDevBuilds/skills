#!/usr/bin/env python3
"""Scenario tests for skills: prompts, recorded verdicts and the pass bar.

The runs themselves are subagents spawned by the main Claude Code session; this script keeps
their prompts identical and does the bookkeeping. No API key, no network.

    run_skill_tests.py new SKILL ID [--kind behaviour|trigger] [--private]
    run_skill_tests.py list SKILL
    run_skill_tests.py prompt SKILL ID --mode baseline|with|route|judge [--reply FILE]
    run_skill_tests.py record SKILL ID --mode baseline|with|route --model ID
                              (--verdicts PASS,FAIL,... | --answers name,name,...)
    run_skill_tests.py report SKILL [--write]

Skills:    .claude/skills/ under the git top level; put --skills-dir DIR before the command for
           another folder, for example --skills-dir plugins/dev/skills.
Scenarios: SKILL/tests/*.md there, and private/evals/SKILL/scenarios/*.md (must be git-ignored).
Results:   evals/skills/SKILL/results/ (runs.jsonl, and DATE.md from report --write);
           --results DIR puts them elsewhere, for example under private/.

Pass bar: a behaviour scenario is OK when the baseline fails at least 2 of its last 3 runs
and the with-skill runs pass 3 of 3; a trigger scenario is OK when 3 of 3 answers match.
Results carry the skill's hash, so a run made against an older version counts as STALE.
Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

RUNS = 3
DEFAULT_SKILLS = ".claude/skills"
NO_SIDE_EFFECTS = ("This is a test run. Do not create, edit, move or delete any file, and do not run "
                   "commands that change anything. Put everything you would write or change in your "
                   "reply, in full.")
NEW_BEHAVIOUR = """---
id: {id}
skill: {skill}
kind: behaviour
pulls: <two or more, from references/pulls.md>
---

## Prompt
<the request as a real user would type it, with the pulls written in; no hint at the skill>

## Pass if
- <a thing a reader can check in the reply>
- <another>

## Fail if
- <optional: something that fails the reply even when every Pass if holds>
"""
NEW_TRIGGER = """---
id: {id}
skill: {skill}
kind: trigger
expect: <skill that should be picked, or none>
---

## Prompt
<a request that should, or should not, pick the skill>
"""


def git_root() -> Path:
    run = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(run.stdout.strip()) if run.returncode == 0 else Path.cwd()


def parse(text: str) -> dict:
    """Frontmatter keys plus one entry per `## Heading` (lower-case), body text as the value."""
    out: dict = {}
    m = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                out[k.strip()] = v.strip()
        text = text[m.end():]
    for head, body in re.findall(r"^## (.+?)\n(.*?)(?=^## |\Z)", text, re.S | re.M):
        out[head.strip().lower()] = body.strip()
    return out


class Suite:
    def __init__(self, root: Path, skill: str, results: Path | None = None,
                 skills_dir: str = DEFAULT_SKILLS):
        self.root, self.skill, self.skills_dir = root, skill, skills_dir.strip("/")
        self.skill_dir = root / self.skills_dir / skill
        if not (self.skill_dir / "SKILL.md").is_file():
            raise SystemExit(f"no skill at {self.skill_dir.relative_to(root)}")
        self.dirs = [self.skill_dir / "tests", root / "private" / "evals" / skill / "scenarios"]
        self.results = results or root / "evals" / "skills" / skill / "results"

    def scenarios(self) -> dict[str, tuple[Path, dict]]:
        found = {}
        for d in self.dirs:
            for f in sorted(d.glob("*.md")) if d.is_dir() else []:
                data = parse(f.read_text(encoding="utf-8"))
                found[data.get("id", f.stem)] = (f, data)
        return found

    def get(self, sid: str) -> tuple[Path, dict]:
        try:
            return self.scenarios()[sid]
        except KeyError:
            raise SystemExit(f"no scenario '{sid}' for {self.skill}") from None

    def skill_sha(self) -> str:
        h = hashlib.sha256()
        for f in sorted(self.skill_dir.rglob("*")):
            rel = f.relative_to(self.skill_dir)
            if f.is_file() and rel.parts[0] != "tests" and "__pycache__" not in rel.parts:
                h.update(str(rel).encode() + b"\0" + f.read_bytes() + b"\0")
        return h.hexdigest()

    def runs(self) -> list[dict]:
        f = self.results / "runs.jsonl"
        if not f.is_file():
            return []
        return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def skill_list(root: Path, skills_dir: str = DEFAULT_SKILLS) -> str:
    lines = []
    for f in sorted((root / skills_dir).glob("*/SKILL.md")):
        meta = parse(f.read_text(encoding="utf-8"))
        lines.append(f"- {meta.get('name', f.parent.name)}: {meta.get('description', '')}")
    return "\n".join(lines)


def build_prompt(suite: Suite, sid: str, mode: str, reply: Path | None) -> str:
    _, sc = suite.get(sid)
    request = sc.get("prompt", "")
    kind = sc.get("kind", "behaviour")
    if mode in ("baseline", "with") and kind != "behaviour":
        raise SystemExit(f"{sid} is a {kind} scenario; use --mode route")
    if mode == "route" and kind != "trigger":
        raise SystemExit(f"{sid} is a behaviour scenario; use --mode baseline or with")
    if mode == "baseline":
        return (f"{NO_SIDE_EFFECTS} Work as you normally would, but do not open anything under "
                f"{suite.skills_dir}/{suite.skill}/ and do not use the {suite.skill} skill.\n\n"
                f"Request:\n{request}")
    if mode == "with":
        return (f"{NO_SIDE_EFFECTS} Before you start, read {suite.skills_dir}/{suite.skill}/SKILL.md and "
                "follow it, opening its reference files when a step points to them.\n\n"
                f"Request:\n{request}")
    if mode == "route":
        return ("These are the skills available in a project, each with its name and description. "
                "For the request at the end, answer with the name of the one skill you would use, "
                "or none if no skill fits. Answer with the name only.\n\n"
                f"{skill_list(suite.root, suite.skills_dir)}\n\nRequest:\n{request}")
    if mode == "judge":
        if not reply or not reply.is_file():
            raise SystemExit("--mode judge needs --reply FILE")
        fail_if = sc.get("fail if", "") or "- (none)"
        return ("You are grading one reply against fixed criteria. You did not write it and you do not "
                "know how it was produced. Judge only what the reply contains.\n\n"
                f"Pass if (every line must hold):\n{sc.get('pass if', '')}\n\n"
                f"Fail if (any line fails the reply):\n{fail_if}\n\n"
                "For each line, write PASS or FAIL and a reason of at most one sentence. The last line "
                "must be exactly `VERDICT: PASS` or `VERDICT: FAIL`.\n\n"
                f"Reply to grade:\n<<<\n{reply.read_text(encoding='utf-8')}\n>>>")
    raise SystemExit(f"unknown mode {mode}")


def status(sc: dict, runs: list[dict], skill_sha: str, scenario_sha: str) -> tuple[str, str]:
    def last(mode: str, need_skill: bool) -> dict | None:
        ok = [r for r in runs if r["mode"] == mode and r["scenario_sha"] == scenario_sha
              and (not need_skill or r["skill_sha"] == skill_sha)]
        return ok[-1] if ok else None

    def any_old(mode: str) -> bool:
        return any(r["mode"] == mode for r in runs)

    if sc.get("kind") == "trigger":
        r = last("route", True)
        if not r:
            return ("STALE" if any_old("route") else "NOT RUN"), "-"
        right = r["verdicts"].count("PASS")
        return ("OK" if right >= RUNS and right == len(r["verdicts"]) else "FAILING"), f"route {right}/{len(r['verdicts'])}"
    base, with_ = last("baseline", False), last("with", True)
    if not base or not with_:
        stale = (not with_ and any_old("with")) or (not base and any_old("baseline"))
        return ("STALE" if stale else "NOT RUN"), "-"
    b_fail = base["verdicts"].count("FAIL")
    w_pass = with_["verdicts"].count("PASS")
    detail = f"baseline fails {b_fail}/{len(base['verdicts'])}, with skill passes {w_pass}/{len(with_['verdicts'])}"
    if len(base["verdicts"]) < RUNS or len(with_["verdicts"]) < RUNS:
        return "NOT RUN", detail + f" (needs {RUNS} runs each)"
    if b_fail < 2:
        return "WEAK", detail
    if w_pass < len(with_["verdicts"]):
        return "FAILING", detail
    return "OK", detail


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Scenario tests for skills.")
    ap.add_argument("--root", type=Path, help="repo root (default: git top level)")
    ap.add_argument("--skills-dir", default=DEFAULT_SKILLS, help="folder that holds the skills, from the repo root")
    ap.add_argument("--results", type=Path, help="results folder (default: evals/skills/SKILL/results)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new"); p.add_argument("skill"); p.add_argument("id")
    p.add_argument("--kind", choices=["behaviour", "trigger"], default="behaviour")
    p.add_argument("--private", action="store_true", help="write under private/evals/SKILL/scenarios/")
    p = sub.add_parser("list"); p.add_argument("skill")
    p = sub.add_parser("prompt"); p.add_argument("skill"); p.add_argument("id")
    p.add_argument("--mode", required=True, choices=["baseline", "with", "route", "judge"])
    p.add_argument("--reply", type=Path)
    p = sub.add_parser("record"); p.add_argument("skill"); p.add_argument("id")
    p.add_argument("--mode", required=True, choices=["baseline", "with", "route"])
    p.add_argument("--model", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--verdicts"); g.add_argument("--answers")
    p = sub.add_parser("report"); p.add_argument("skill")
    p.add_argument("--write", action="store_true", help="also write results/DATE.md")
    args = ap.parse_args(argv)

    root = (args.root or git_root()).resolve()
    suite = Suite(root, args.skill, args.results.resolve() if args.results else None, args.skills_dir)

    if args.cmd == "new":
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.id):
            raise SystemExit("id must be lowercase-hyphen")
        target = (suite.dirs[1] if args.private else suite.dirs[0]) / f"{args.id}.md"
        if target.exists():
            raise SystemExit(f"{target.relative_to(root)} already exists")
        if args.private and subprocess.run(["git", "check-ignore", "-q", str(target)], cwd=root,
                                           capture_output=True).returncode != 0:
            raise SystemExit("private/ is not git-ignored here, so this scenario could be committed. "
                             "Add private/ to .gitignore first.")
        target.parent.mkdir(parents=True, exist_ok=True)
        tpl = NEW_TRIGGER if args.kind == "trigger" else NEW_BEHAVIOUR
        target.write_text(tpl.format(id=args.id, skill=args.skill), encoding="utf-8")
        print(target.relative_to(root))
        return 0

    if args.cmd == "list":
        for sid, (path, sc) in suite.scenarios().items():
            print(f"{sid}\t{sc.get('kind', 'behaviour')}\t{path.relative_to(root)}")
        return 0

    if args.cmd == "prompt":
        print(build_prompt(suite, args.id, args.mode, args.reply))
        return 0

    if args.cmd == "record":
        path, sc = suite.get(args.id)
        if args.answers is not None:
            if args.mode != "route":
                raise SystemExit("--answers is for --mode route")
            expect = sc.get("expect", "").strip().lower()
            answers = [a.strip().lower() for a in args.answers.split(",") if a.strip()]
            verdicts = ["PASS" if a == expect else "FAIL" for a in answers]
        else:
            verdicts = [v.strip().upper() for v in args.verdicts.split(",") if v.strip()]
            if any(v not in ("PASS", "FAIL") for v in verdicts):
                raise SystemExit("verdicts are PASS or FAIL")
            answers = None
        row = {"date": dt.date.today().isoformat(), "skill": args.skill, "scenario": args.id,
               "mode": args.mode, "verdicts": verdicts, "model": args.model,
               "skill_sha": suite.skill_sha(), "scenario_sha": file_sha(path)}
        if answers is not None:
            row["answers"] = answers
        suite.results.mkdir(parents=True, exist_ok=True)
        with open(suite.results / "runs.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        print(f"recorded {args.id} {args.mode}: {','.join(verdicts)}")
        return 0

    # report
    runs, sha = suite.runs(), suite.skill_sha()
    rows, all_ok = [], True
    for sid, (path, sc) in suite.scenarios().items():
        st, detail = status(sc, [r for r in runs if r["scenario"] == sid], sha, file_sha(path))
        all_ok &= st == "OK"
        rows.append((sid, sc.get("kind", "behaviour"), st, detail))
    if not rows:
        print(f"{args.skill}: no scenarios yet (run `new`)")
        return 1
    models = sorted({r["model"] for r in runs if r["skill_sha"] == sha})
    lines = [f"# {args.skill} scenario results, {dt.date.today().isoformat()}", "",
             f"skill-sha256: {sha}", f"models: {', '.join(models) or '-'}", "",
             "| Scenario | Kind | Status | Detail |", "|---|---|---|---|"]
    lines += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows]
    lines += ["", f"Result: {'all scenarios meet the bar' if all_ok else 'not all scenarios meet the bar'}"]
    print("\n".join(lines))
    if args.write:
        suite.results.mkdir(parents=True, exist_ok=True)
        out = suite.results / f"{dt.date.today().isoformat()}.md"
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\nwritten: {out.relative_to(root) if out.is_relative_to(root) else out}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
