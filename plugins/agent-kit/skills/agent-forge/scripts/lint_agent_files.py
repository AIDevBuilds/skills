#!/usr/bin/env python3
"""Lint subagent files, SKILL.md files, their references and CLAUDE.md.

    python3 lint_agent_files.py [--strict] [--staged] [--root DIR] [FILE ...]

With no FILE it checks `agents/*.md`, `skills/*/SKILL.md` and `skills/*/references/*.md` in
`.claude/`, in each `plugins/*/` and at the root (the git top level, or the current folder).
`--staged` reads each FILE from the git index instead of the working tree (pre-commit).

Findings print as `path:line: ERROR|WARN code message`. Errors always fail; warnings fail only
with `--strict`. Exit 0 when nothing fails, 1 otherwise, 2 on bad usage.

Errors                                   Warnings (errors under --strict)
  WA01 no frontmatter                      WA10 description over 300 characters
  WA02 name missing or badly formed        WA11 description does not open with its trigger
  WA03 name does not match folder/file     WA12 description in first or second person
  WA04 description missing or > 1024       WA13 over the line budget (skill 150, agent 120)
  WA05 relative link to a missing file     WA14 agent model is an alias or inherit
                                           WA15 agent has no tools line
                                           WA16 a step has no "Done when:" line
                                           WA17 reference over 100 lines with no contents list
                                           WA18 reference links to another reference
                                           WA19 em-dash in the text

Standard library only, so it runs anywhere the skill is copied.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

SKILL_BUDGET, AGENT_BUDGET, REF_TOC_AT, DESC_BUDGET, DESC_MAX = 150, 120, 100, 300, 1024
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FULL_MODEL = re.compile(r"^claude-[a-z]+-\d+(?:-\d+)*(?:-\d{8})?$")
TRIGGER = re.compile(r"\b(use|used|run|invoke)\b[^.]{0,40}?\b(when|before|after|for|to|whenever)\b", re.I)
PERSON = re.compile(r"(^|[.;:]\s*)(I|I'm|I'll|You|You'll|We)\b|\b(I can|I will|you can|you should)\b")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
STEP = re.compile(r"^###\s+(?:Step\s+)?\d+[.:)]?\s")
HEADING = re.compile(r"^(#{1,3})\s")


@dataclass
class Finding:
    path: str
    line: int
    level: str
    code: str
    msg: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.level} {self.code} {self.msg}"


def kind_of(rel: str) -> str:
    p = Path(rel)
    if p.name == "SKILL.md":
        return "skill"
    if p.parent.name == "agents" and p.suffix == ".md":
        return "agent"
    if p.parent.name == "references" and p.suffix == ".md":
        return "reference"
    return "context"


def frontmatter(lines: list[str]) -> tuple[dict[str, tuple[str, int]], int] | None:
    """Simple `key: value` frontmatter; returns ({key: (value, line)}, end index) or None."""
    if not lines or lines[0].strip() != "---":
        return None
    out: dict[str, tuple[str, int]] = {}
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            return out, i
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if m:
            out[m.group(1)] = (m.group(2).strip().strip("'\""), i + 1)
    return None


def unfenced(lines: list[str]):
    """Yield (line number, text) for lines outside ``` fences."""
    fenced = False
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            yield n, line


def lint_text(rel: str, text: str, root: Path) -> list[Finding]:
    found: list[Finding] = []
    kind = kind_of(rel)
    lines = text.splitlines()

    def add(level: str, code: str, line: int, msg: str) -> None:
        found.append(Finding(rel, line, level, code, msg))

    body_start = 0
    if kind in ("skill", "agent"):
        fm = frontmatter(lines)
        if fm is None:
            add("ERROR", "WA01", 1, "no frontmatter block (--- name/description ---)")
        else:
            meta, body_start = fm
            name, nline = meta.get("name", ("", 1))
            expected = Path(rel).parent.name if kind == "skill" else Path(rel).stem
            if not NAME.match(name) or len(name) > 64 or re.search(r"claude|anthropic", name):
                add("ERROR", "WA02", nline, f"name '{name}' must be lowercase-hyphen, at most 64 "
                    "characters, without 'claude' or 'anthropic'")
            elif name != expected:
                add("ERROR", "WA03", nline, f"name '{name}' does not match '{expected}'")
            desc, dline = meta.get("description", ("", 1))
            if not desc or len(desc) > DESC_MAX:
                add("ERROR", "WA04", dline, f"description missing or over {DESC_MAX} characters")
            else:
                if len(desc) > DESC_BUDGET:
                    add("WARN", "WA10", dline, f"description is {len(desc)} characters (budget {DESC_BUDGET})")
                if not TRIGGER.search(desc[:90]):
                    add("WARN", "WA11", dline, "description should open with when it applies ('Use when ...')")
                if PERSON.search(desc):
                    add("WARN", "WA12", dline, "description should be third person (no I, you, we)")
            if kind == "agent":
                model, mline = meta.get("model", ("", 1))
                if not FULL_MODEL.match(model):
                    add("WARN", "WA14", mline, f"model '{model or 'missing'}' is not a full model ID")
                if "tools" not in meta:
                    add("WARN", "WA15", 1, "no tools line: the agent inherits every tool")

    budget = {"skill": SKILL_BUDGET, "agent": AGENT_BUDGET}.get(kind)
    if budget and len(lines) > budget:
        add("WARN", "WA13", budget + 1, f"{len(lines)} lines (budget {budget}); move detail to references/")

    base = (root / rel).parent
    body = [(n, l) for n, l in unfenced(lines) if n > body_start]
    for n, line in body:
        for target in LINK.findall(re.sub(r"`[^`]*`", "", line)):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target[0] in "#{<":
                continue
            path = target.split("#", 1)[0]
            if path and not (base / path).exists():
                add("ERROR", "WA05", n, f"link to missing file '{path}'")
            elif kind == "reference" and path.endswith(".md") and (
                    "/" not in path or "references/" in path):
                add("WARN", "WA18", n, f"reference links to another reference '{path}'; keep one level")
        if "—" in line:
            add("WARN", "WA19", n, "em-dash; use a comma, colon, semicolon or full stop")

    if kind in ("skill", "agent"):
        open_step: int | None = None
        has_done = False
        for n, line in body:
            if HEADING.match(line):
                if open_step is not None and not has_done:
                    add("WARN", "WA16", open_step, "step has no 'Done when:' line")
                open_step, has_done = (n, False) if STEP.match(line) else (None, False)
            elif open_step is not None and "done when" in line.lower():
                has_done = True
        if open_step is not None and not has_done:
            add("WARN", "WA16", open_step, "step has no 'Done when:' line")

    if kind == "reference" and len(lines) > REF_TOC_AT:
        head = "\n".join(lines[:20]).lower()
        if "contents" not in head:
            add("WARN", "WA17", 1, f"{len(lines)} lines and no contents list near the top")
    return found


def default_files(root: Path) -> list[str]:
    pats = [base + p for base in (".claude/", "plugins/*/", "")
            for p in ("agents/*.md", "skills/*/SKILL.md", "skills/*/references/*.md")]
    return sorted(str(p.relative_to(root)) for pat in pats for p in root.glob(pat))


def git_root() -> Path:
    run = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(run.stdout.strip()) if run.returncode == 0 else Path.cwd()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Lint agent, skill and CLAUDE.md files.")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--strict", action="store_true", help="warnings fail too")
    ap.add_argument("--staged", action="store_true", help="read files from the git index")
    ap.add_argument("--root", type=Path, help="repo root (default: git top level)")
    args = ap.parse_args(argv)
    root = (args.root or git_root()).resolve()

    files = []
    for f in args.files or default_files(root):
        p = Path(f) if Path(f).is_absolute() else Path.cwd() / f
        try:
            files.append(str(p.resolve().relative_to(root)))
        except ValueError:
            files.append(f)

    findings: list[Finding] = []
    for rel in files:
        if args.staged:
            run = subprocess.run(["git", "show", f":{rel}"], capture_output=True, cwd=root)
            if run.returncode != 0:
                print(f"{rel}: not in the index", file=sys.stderr)
                return 2
            text = run.stdout.decode("utf-8", errors="replace")
        else:
            path = root / rel
            if not path.is_file():
                print(f"{rel}: no such file", file=sys.stderr)
                return 2
            text = path.read_text(encoding="utf-8", errors="replace")
        findings += lint_text(rel, text, root)

    for f in findings:
        print(f)
    errors = sum(f.level == "ERROR" for f in findings)
    warns = len(findings) - errors
    failing = errors + (warns if args.strict else 0)
    print(f"{len(files)} file(s): {errors} error(s), {warns} warning(s)"
          + (" (strict)" if args.strict else ""), file=sys.stderr)
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
