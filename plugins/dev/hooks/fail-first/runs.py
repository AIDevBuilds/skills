"""Test runs and edits, recorded per session from hook payloads. Shared by the fail-first and
prove-done hooks, so a test run is read once and judged the same way everywhere.

Nothing here reads the transcript. State holds timestamps, commands (with VAR=value settings
removed), results, failing test ids and file paths (edited files, and files named in a failure),
in the system temp folder, one file per session.
Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path

# Commands that run tests. FAIL_FIRST_TEST_REGEX adds more.
TEST_COMMAND = re.compile(
    r"(?:^|[\s;&|(/])(?:"
    r"pytest|py\.test|-m\s+(?:pytest|unittest)|vitest|jest|mocha|ava|tap|"
    r"go\s+test|cargo\s+(?:test|nextest)|rspec|phpunit|minitest|"
    r"(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test(?::[\w:-]+)?|make\s+(?:test|check)|tox|nox|"
    r"dotnet\s+test|gradle\w*\s+test|mvn\w*\s+test|mix\s+test|swift\s+test|ctest"
    r")(?=$|[\s;&|)])"
)

# Failures that never reached an assertion: import, setup and compile errors.
SETUP_ERRORS = [
    r"ModuleNotFoundError", r"ImportError", r"SyntaxError", r"IndentationError",
    r"errors? during collection", r"ERROR collecting", r"fixture '[^']+' not found",
    r"NameError: name '[^']+' is not defined",
    r"Cannot find module", r"Failed to load url", r"Failed to resolve import",
    r"ReferenceError: [\w$]+ is not defined", r"TypeError: [\w.$]+ is not a function",
    r"is not a constructor", r"Transform failed", r"error TS\d{4}:",
    r"\bundefined: \w+", r"\[build failed\]", r"\[setup failed\]", r"cannot find package",
    r"error\[E\d{4}\]", r"could not compile",
]
NO_TESTS = [
    r"no tests ran", r"collected 0 items", r"No test files found", r"No tests found",
    r"no tests to run", r"\[no test files\]", r"running 0 tests", r"\bRan 0 tests\b",
]
# Summary lines that report failures even when a pipe (`| tail`) hid the exit code.
FAILED_COUNT = [
    r"\b([1-9]\d*) failed\b",                  # pytest, jest, vitest
    r"FAILED \((?:failures|errors)=([1-9]\d*)",  # unittest
    r"test result: FAILED",                     # cargo
    r"^--- FAIL: ",                             # go
    r"^FAIL\s",                                 # go, jest file lines
]
# pytest counts collection, import and fixture errors apart from failures: "2 passed, 1 error in 0.05s".
ERROR_COUNT = [
    r"^=*\s*(?:\d+ [a-z ]+, )*[1-9]\d* errors?(?:, \d+ [a-z ]+)* in \d[\d.]*s\b",
    r"\b[1-9]\d* errors? during collection\b",
]
# Proof that an assertion ran and failed. Anchored to how runners print it: the bare words "assert"
# and "expected" also appear in quoted source lines and in messages like "SyntaxError: expected ':'".
ASSERTION_FAILED = [
    r"(?:^\s*|^E\s+|: | - )(?:[\w.]+\.)?AssertionError\b",
    r"^E\s+assert\b",                         # pytest
    r"^\S+:\d+: assert\b",                    # pytest --tb=line
    r"^FAILED \S.* - assert\b",               # pytest summary
    r"\bexpect\(received\)",                  # jest
    r"^\s*[Ee]xpected: ",                     # jest, rspec
    r"^\s*→ expected ",                       # vitest
    r"^\s*--- FAIL: ",                        # go: the test function ran
]
# The runner itself is missing: what the shell or Python prints instead of test output.
NOT_FOUND = re.compile(r"command not found(?:: \S+)?$|^\S*sh: (?:\d+: )?\S+: not found$|"
                       r"^\S*python[\d.]*(?:\.exe)?: No module named \S+$")
# Failing test ids, per runner.
FAILING_ID = [
    r"^FAILED (?!\()(\S+)",              # pytest: FAILED tests/test_x.py::test_y
    r"^(?:FAIL|ERROR): (\S+ \([\w.]+\))",  # unittest: FAIL: test_y (tests.test_x.C)
    r"^--- FAIL: (\S+)",                 # go
    r"^\s*(?:FAIL)\s+(\S+\.(?:test|spec)\.[jt]sx?)",  # jest / vitest file
    r"^\s*[×✕✗]\s+(.+?)(?:\s+\d+ms)?$",  # jest / vitest test name
    r"^\s*FAIL\s+(\S+\s+>\s+.+)$",       # vitest: FAIL  src/x.test.ts > suite > name
]
CODE_PATH = re.compile(r"[\w./-]+\.(?:py|[cm]?[jt]sx?|go|rs|rb|java|kt|php|cs|swift|ex|exs)\b")
KEEP_RUNS = 20


def state_path(session_id: str) -> Path:
    base = Path(os.environ.get("FAIL_FIRST_STATE") or Path(tempfile.gettempdir()) / "fail-first")
    safe = re.sub(r"[^\w-]", "_", session_id or "no-session")[:80]
    return base / f"{safe}.json"


def load(session_id: str) -> dict:
    p = state_path(session_id)
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {"runs": [], "source_edits": []}


def save(session_id: str, state: dict) -> None:
    p = state_path(session_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    os.replace(tmp, p)


def clear(session_id: str) -> None:
    try:
        state_path(session_id).unlink()
    except OSError:
        pass


INSTALL = re.compile(r"\b(?:pip3?|uv|pipx|poetry|npm|pnpm|yarn|bun|brew|apt(?:-get)?|cargo|go)\s+(?:install|add|i|get)\b")


def is_test_command(command: str) -> bool:
    """True when some part of the command (split on &&, ||, ; and newlines) runs tests."""
    extra = os.environ.get("FAIL_FIRST_TEST_REGEX")
    for part in re.split(r"&&|\|\||;|\n", command or ""):
        if INSTALL.search(part):
            continue
        if TEST_COMMAND.search(part) or (extra and re.search(extra, part)):
            return True
    return False


def strip_settings(command: str) -> str:
    """Drop VAR=value settings so a token in an env setting is never stored."""
    return re.sub(r"(?:(?<=^)|(?<=[\s;&|(]))[A-Za-z_][A-Za-z0-9_]*=(?:'[^']*'|\"[^\"]*\"|\S*)\s*", "", command).strip()


def _first(patterns, text, flags=re.M):
    for p in patterns:
        m = re.search(p, text, flags)
        if m:
            return m.group(0)
    return None


def _never_started(exit_code: int, output: str) -> bool:
    """The test command was not found or could not be run. A pipe hides exit 127, so output that
    holds nothing but not-found lines counts too."""
    if exit_code in (126, 127):
        return True
    lines = [l.strip() for l in output.splitlines() if l.strip() and not re.match(r"Exit code \d+$", l)]
    return bool(lines) and all(NOT_FOUND.search(l) for l in lines)


def judge(exit_code: int, output: str) -> dict:
    """red | green | error | none, with the failing ids and code paths the output names."""
    ids = []
    for p in FAILING_ID:
        ids += [m.strip() for m in re.findall(p, output, re.M)]
    ids = list(dict.fromkeys(i for i in ids if i))[:30]
    paths = list(dict.fromkeys(CODE_PATH.findall(output)))[:60]
    failed = _first(FAILED_COUNT, output)
    errors = _first(ERROR_COUNT, output)
    if errors and not failed:
        err = _first(SETUP_ERRORS, output) or errors.strip("= ")
        result, why = "error", f"failed before any assertion ({err})"
    elif not failed and _never_started(exit_code, output):
        result, why = "none", "the test command was not found or could not start"
    elif _first(NO_TESTS, output) and not failed:
        result, why = "none", "no test ran"
    elif exit_code != 0 or failed:
        err = _first(SETUP_ERRORS, output)
        if err and not _first(ASSERTION_FAILED, output):
            result, why = "error", f"failed before any assertion ({err})"
        else:
            result, why = "red", "tests failed"
    else:
        result, why = "green", "tests passed"
    return {"result": result, "why": why, "failing": ids, "paths": paths}


def record_run(session_id: str, command: str, exit_code: int, output: str) -> dict:
    run = {"at": time.time(), "cmd": strip_settings(command)[:300], "exit": exit_code}
    run.update(judge(exit_code, output or ""))
    state = load(session_id)
    state["runs"] = (state.get("runs", []) + [run])[-KEEP_RUNS:]
    save(session_id, state)
    return run


def record_edit(session_id: str, path: str, kind: str) -> None:
    state = load(session_id)
    state.setdefault("source_edits" if kind == "source" else "test_edits", []).append(
        {"at": time.time(), "path": path})
    for k in ("source_edits", "test_edits"):
        state[k] = state.get(k, [])[-KEEP_RUNS:]
    save(session_id, state)


def last_run(state: dict) -> dict | None:
    runs = state.get("runs") or []
    return runs[-1] if runs else None
