#!/usr/bin/env python3
"""fail-first: no new production code until a test has been seen failing. Off by default.

One script for four hook events (it reads hook_event_name from the payload on stdin):
  PreToolUse  Edit|Write|MultiEdit  the gate: may block an edit to a source file
  PreToolUse  Bash                  blocks shell writes to source files (use Edit, which is checked)
  PostToolUse / PostToolUseFailure  records test runs (result, failing ids) and file edits
  SessionStart                      clears the session's record on startup and /clear

The gate, for an edit to a source file:
  no test has run in this session           -> block
  last run red (failed on an assertion)     -> allow; warn if no failing test names the file
  last run ran no tests                     -> block: run the test for this behaviour
  last run failed before any assertion      -> allow with a warning: add only what lets it run
  last run green, the edit adds a function
    or a branch, or creates a file           -> block: new behaviour needs a failing test first
  last run green, nothing added (a refactor) -> allow
  anything it cannot judge                   -> allow with a warning, never block
No model call, no network. Test files, docs, config and anything outside the repo pass untouched.

Turn it on (either):
  FAIL_FIRST=1 in the environment (FAIL_FIRST=0 forces it off), or
  .claude/fail-first.json in the repo: {"on": true}
Optional keys in that file: "source", "tests", "ignore" (lists of glob patterns that extend the
built-in ones). FAIL_FIRST_TEST_REGEX adds test commands. Always exits 0.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import shlex
import sys
import time
from fnmatch import fnmatch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runs  # noqa: E402

SOURCE_EXT = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".rb",
    ".php", ".cs", ".swift", ".c", ".cc", ".cpp", ".h", ".hpp", ".scala", ".ex", ".exs",
    ".vue", ".svelte",
}
TEST_GLOBS = [
    "test_*.py", "*_test.py", "conftest.py", "*.test.*", "*.spec.*", "*_test.go", "*_spec.rb",
    "tests/*", "*/tests/*", "test/*", "*/test/*", "__tests__/*", "*/__tests__/*",
    "spec/*", "*/spec/*", "testdata/*", "*/testdata/*", "fixtures/*", "*/fixtures/*",
]
IGNORE_GLOBS = ["docs/*", ".github/*", ".claude/*", "*.config.*", "setup.py", "noxfile.py",
                "*/migrations/*", "migrations/*"]
# Lines that add behaviour: a new function or class, or a new branch.
DEFINES = re.compile(
    r"^\s*(?:async\s+)?def\s+\w|^\s*class\s+\w|\bfunction\b\s*\*?\s*\w*\s*\(|=>|^\s*func\s|"
    r"^\s*(?:pub\s+)?fn\s|^\s*(?:export\s+)?(?:const|let)\s+\w+\s*=\s*(?:async\s*)?\("
)
BRANCHES = re.compile(
    r"^\s*(?:if|elif|else|for|while|switch|case|match|try|except|catch|unless|when|guard)\b|"
    r"\}\s*else\b|\?[^:?]+:|\bif\b.+\belse\b|&&|\|\|"
)
STRINGS = re.compile(r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`[^`]*`")
WRITERS = {"sed", "gsed", "perl", "tee", "ruby"}
# Inline code that writes files (python - <<EOF ... open(p, "w"), node -e "fs.writeFileSync(...)").
CODE_WRITES = re.compile(r"write_text\(|write_bytes\(|open\([^)]*['\"][wax]b?\+?['\"]|writeFileSync|"
                         r"writeFile\(|File\.write|fs\.promises\.writeFile|shutil\.(?:copy|move)")
QUOTED_PATH = re.compile(r"['\"]([\w./-]+\.(?:py|[cm]?[jt]sx?|go|rs|rb|java|kt|php|cs|swift|ex|exs))['\"]")


# ---------- settings ----------

def repo_root(cwd: str) -> Path | None:
    p = Path(cwd or ".").resolve()
    for d in [p, *p.parents]:
        if (d / ".git").exists():
            return d
    return None


def config(root: Path | None) -> dict:
    if not root:
        return {}
    try:
        data = json.loads((root / ".claude" / "fail-first.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def is_on(cfg: dict) -> bool:
    env = os.environ.get("FAIL_FIRST", "").strip().lower()
    if env in ("0", "off", "false", "no"):
        return False
    if env in ("1", "on", "true", "yes"):
        return True
    return cfg.get("on") is True


def classify(path: str, root: Path | None, cfg: dict) -> str:
    """source | test | ignore"""
    if not path or not root:
        return "ignore"
    p = Path(path)
    p = (p if p.is_absolute() else root / p).resolve()
    try:
        rel = p.relative_to(root.resolve()).as_posix()
    except ValueError:
        return "ignore"  # outside the repo
    match = lambda globs: any(fnmatch(rel, g) or fnmatch(p.name, g) for g in globs)
    if match(cfg.get("ignore", [])) or match(IGNORE_GLOBS):
        return "ignore"
    if match(cfg.get("tests", [])) or match(TEST_GLOBS):
        return "test"
    if match(cfg.get("source", [])) or p.suffix in SOURCE_EXT:
        return "source"
    return "ignore"


# ---------- output ----------

def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": "fail-first: " + reason}}))


def warn(text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "additionalContext": "fail-first: " + text}}))


# ---------- the gate ----------

def added_behaviour(old: str, new: str) -> str | None:
    """Names what the change adds (a function, a branch), or None for a pure rearrangement."""
    removed, added = [], []
    for line in difflib.ndiff(old.splitlines(), new.splitlines()):
        if line.startswith("- "):
            removed.append(line[2:])
        elif line.startswith("+ "):
            added.append(line[2:])
    def count(rx, lines):
        code = [STRINGS.sub("''", l) for l in lines if not l.strip().startswith(("#", "//", "*", "/*"))]
        return sum(len(rx.findall(l)) for l in code)
    if count(DEFINES, added) > count(DEFINES, removed):
        return "a new function or class"
    if count(BRANCHES, added) > count(BRANCHES, removed):
        return "a new branch or condition"
    return None


def change_of(tool: str, ti: dict, path: Path) -> tuple[str, str] | None:
    """(old, new) text of the edit, or None when it cannot be worked out."""
    if tool == "Edit":
        return ti.get("old_string", ""), ti.get("new_string", "")
    if tool == "MultiEdit":
        edits = ti.get("edits") or []
        return "\n".join(e.get("old_string", "") for e in edits), "\n".join(e.get("new_string", "") for e in edits)
    if tool == "Write":
        try:
            old = path.read_text(errors="replace") if path.is_file() else ""
        except OSError:
            return None
        return old, ti.get("content", "")
    return None


def ago(t: float) -> str:
    s = int(time.time() - t)
    return f"{s}s ago" if s < 120 else f"{s // 60} min ago"


def gate_edit(d: dict, root: Path | None, cfg: dict) -> None:
    tool, ti = d.get("tool_name"), d.get("tool_input") or {}
    path = ti.get("file_path", "")
    if classify(path, root, cfg) != "source":
        return
    p = Path(path) if Path(path).is_absolute() else (root / path)
    rel = p.resolve().relative_to(root.resolve()).as_posix()
    state = runs.load(d.get("session_id", ""))
    run = runs.last_run(state)
    if run is None:
        deny(f"no test has run in this session, so nothing shows {rel} needs to change. For new "
             "behaviour: write or update a test, run it and see it fail on its assertion, then edit "
             f"{rel}. For a refactor: run the tests first; on green, edits that add no function or "
             "branch pass.")
        return
    when = f"last test run `{run['cmd'][:80]}`, {ago(run['at'])}"
    if run["result"] == "none":
        deny(f"the {when} ran no tests ({run['why']}). Run the test for this behaviour so it fails, then edit {rel}.")
        return
    if run["result"] == "error":
        warn(f"the {when} failed before any assertion ({run['why']}). Add only what lets the test "
             "run (an import, a stub returning a placeholder), then run it again and see it fail "
             "on its assertion before writing the behaviour.")
        return
    if run["result"] == "red":
        stem = re.sub(r"\.\w+$", "", p.name).lower()
        names = " ".join(run.get("failing", []) + run.get("paths", [])).lower()
        if run.get("failing") and stem not in names:
            warn(f"the failing tests ({', '.join(run['failing'][:3])}) do not name {rel}. Check "
                 "this edit is what makes them pass; anything else waits for its own failing test.")
        return
    change = change_of(tool, ti, p)
    if change is None:
        warn(f"tests are green ({when}) and this edit could not be read. If it adds behaviour, "
             "write a failing test first.")
        return
    old, new = change
    if tool == "Write" and not old:
        deny(f"tests are green ({when}) and this creates {rel}. New code needs a failing test "
             "first: write it, run it red, then create the file.")
        return
    what = added_behaviour(old, new)
    if what:
        deny(f"tests are green ({when}) and this edit to {rel} adds {what}. New behaviour needs a "
             "failing test first: write the test, run it red, then make this edit. A refactor "
             "that adds no function or branch is allowed on green.")


def shell_targets(command: str) -> list[str]:
    """Files a shell command writes: redirect targets and files given to sed -i, perl -i, tee."""
    body = re.sub(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?^\s*\2\s*$", "", command, flags=re.S | re.M)
    try:
        lex = shlex.shlex(body, posix=True, punctuation_chars=";&|()<>")
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return []
    targets, i = [], 0
    while i < len(tokens):
        t = tokens[i]
        if t in (">", ">>", ">|", "&>", "&>>") and i + 1 < len(tokens):
            targets.append(tokens[i + 1])
            i += 2
            continue
        if t in WRITERS:
            j, args = i + 1, []
            while j < len(tokens) and not (tokens[j] and set(tokens[j]) <= set(";&|()<>")):
                args.append(tokens[j])
                j += 1
            in_place = t == "tee" or any(a.startswith("-i") or a == "--in-place" or
                                         (a.startswith("-") and "i" in a[1:] and t == "perl") for a in args)
            if in_place:
                targets += [a for a in args if runs.CODE_PATH.fullmatch(a)]
            i = j
            continue
        i += 1
    if CODE_WRITES.search(command):
        targets += QUOTED_PATH.findall(command)  # paths named inside inline code that writes files
    return [x for x in targets if x not in ("/dev/null", "/dev/stderr", "/dev/stdout") and not x.startswith("&")]


def gate_bash(d: dict, root: Path | None, cfg: dict) -> None:
    command = (d.get("tool_input") or {}).get("command", "")
    hits = [t for t in shell_targets(command) if classify(t, root, cfg) == "source"]
    if hits:
        deny(f"this command writes the source file {', '.join(sorted(set(hits)))} from the shell, "
             "where fail-first cannot check it. Make the change with the Edit or Write tool.")


# ---------- the recorder ----------

def record(d: dict, root: Path | None, cfg: dict) -> None:
    sid, tool, ti = d.get("session_id", ""), d.get("tool_name"), d.get("tool_input") or {}
    event = d.get("hook_event_name")
    if tool == "Bash":
        command = ti.get("command", "")
        if not runs.is_test_command(command) or d.get("is_interrupt"):
            return
        if event == "PostToolUseFailure":
            err = str(d.get("error") or "")
            m = re.match(r"Exit code (\d+)", err)
            code, out = (int(m.group(1)) if m else 1), err
        else:
            resp = d.get("tool_response") or {}
            if isinstance(resp, dict) and resp.get("interrupted"):
                return
            code = 0
            out = "\n".join(str(resp.get(k) or "") for k in ("stdout", "stderr")) if isinstance(resp, dict) else str(resp)
        runs.record_run(sid, command, code, out)
    elif tool in ("Edit", "Write", "MultiEdit") and event == "PostToolUse":
        kind = classify(ti.get("file_path", ""), root, cfg)
        if kind in ("source", "test"):
            runs.record_edit(sid, ti.get("file_path", ""), kind)


def main() -> int:
    try:
        d = json.load(sys.stdin)
    except ValueError:
        return 0
    root = repo_root(d.get("cwd", ""))
    cfg = config(root)
    if not is_on(cfg):
        return 0
    event, tool = d.get("hook_event_name"), d.get("tool_name")
    try:
        if event == "SessionStart":
            if d.get("source") in ("startup", "clear"):
                runs.clear(d.get("session_id", ""))
        elif event == "PreToolUse" and tool in ("Edit", "Write", "MultiEdit"):
            gate_edit(d, root, cfg)
        elif event == "PreToolUse" and tool == "Bash":
            gate_bash(d, root, cfg)
        elif event in ("PostToolUse", "PostToolUseFailure"):
            record(d, root, cfg)
    except Exception as e:  # a broken hook must never stop work
        print(f"fail-first: internal error, edit allowed ({type(e).__name__}: {e})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
