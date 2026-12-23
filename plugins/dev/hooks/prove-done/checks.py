"""Which shell commands count as a check of the code, and what a finished one says.

Test output is judged by fail-first's runs.py, so both hooks read a test run the same way.
Standard library only.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fail-first"))
import runs  # noqa: E402

PM = r"(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:-\S+\s+)*"
PRE, END = r"(?:^|[\s;&|(/])(?:", r")(?=$|[\s;&|)])"
KINDS = [
    ("test", PRE + r"playwright\s+test|cypress\s+run|bun\s+test|deno\s+test|" + PM + r"[\w-]*:?test[\w:-]*" + END),
    ("lint", PRE + r"eslint|oxlint|biome\s+(?:check|lint|ci)|ruff(?!\s+format)|flake8|pylint|golangci-lint|"
             r"go\s+vet|cargo\s+clippy|shellcheck|rubocop|stylelint|ktlint|swiftlint|pre-commit\s+run|"
             r"make\s+lint|" + PM + r"lint[\w:-]*" + END),
    ("type check", PRE + r"tsc|vue-tsc|svelte-check|astro\s+check|mypy|pyright|basedpyright|cargo\s+check|"
             r"-m\s+(?:py_compile|compileall)|node\s+--check|bash\s+-n|make\s+typecheck|"
             + PM + r"(?:type-?check|types?|check|tsc)[\w:-]*" + END),
    ("build", PRE + r"(?:vite|next|astro|webpack|nest|ng|docker|go|cargo|dotnet|swift)\s+build|xcodebuild|"
             r"gradlew?\s+(?:build|assemble)\w*|mvnw?\s+(?:compile|package|verify|install)|"
             r"make(?:\s+(?:all|build))?|" + PM + r"build[\w:-]*" + END),
    # Running the code itself: evidence that it works, never that tests pass.
    ("run", r"^\s*(?:(?:uv|poetry|pipenv)\s+run\s+|npx\s+(?:-y\s+)?|time\s+)?(?:"
            r"(?:\S*/)?python[\d.]*\s+(?!-V|--version)\S|node\s+(?!-v|--version)\S|"
            r"deno\s+run|bun\s+(?:run\s+)?\S+\.[jt]sx?|tsx|ts-node|go\s+run|cargo\s+run|"
            r"(?:ruby|php|bash|sh|zsh)\s+(?!-v|--version)\S|\./\S+|"
            r"curl\b.*\b(?:localhost|127\.0\.0\.1)|" + PM + r"(?:start|preview|e2e)\b)"),
]
KINDS = [(k, re.compile(p)) for k, p in KINDS]
# verify-ui's script prints its own verdict. Its look and serve commands check nothing.
PAGE_CHECK = re.compile(r"\bverify_ui\.mjs['\"]?\s+(\w+)")
PAGE_VERDICT = re.compile(r"^verify-ui: (PASS|FAIL|NOT PROVEN)\b", re.M)
# Comparisons of an old and a new side: this plugin's ab_run.py prints a verdict, others only count as run.
COMPARE = re.compile(r"\bab_run\.py['\"]?\s+run\b|(?:^|[\s;&|(])(?:hyperfine|benchstat|pytest-benchmark)\s|--benchmark-compare\b")
COMPARE_VERDICT = re.compile(r"^ab_run: (FASTER|SLOWER|NO DIFFERENCE|INCONCLUSIVE)$", re.M)
# Commands that only mention a runner (grep pytest, echo "npm test", git commit).
READERS = re.compile(r"^\s*(?:grep|rg|ag|cat|bat|less|head|tail|echo|printf|which|type|whereis|command\s+-v|"
                     r"ls|find|fd|git|gh|sed|awk|man|open|code|cp|mv|mkdir|touch|export|jq|wc|diff)\b")
NOT_A_RUN = re.compile(r"\s(?:--version|--help|--collect-only|--listTests|--list|--showConfig|--init)\b")
# These run a check that is meant to fail, or on another copy of the code.
MEANT_TO_FAIL = re.compile(r"proof_log\.py['\"]?\s+(?:red|undo-check|start|report|reset)\b|\btrees\.py\b")
# Failure lines of linters, type checkers and builds, for when a pipe hides the exit code.
CHECK_FAILED = re.compile(
    r"error TS\d+:|✖ \d+ problems? \([1-9]|^Found [1-9]\d* errors?\b|\b[1-9]\d* errors?, \d+ warnings?|"
    r"npm (?:ERR!|error)|^error(?:\[E\d+\])?: |could not compile|Build failed|Failed to compile|"
    r"BUILD FAILED|^make: \*\*\*|ELIFECYCLE", re.M)
TRACEBACK = re.compile(r"^Traceback \(most recent call last\)|^\S*(?:Error|Exception): ", re.M)
SELECTOR = re.compile(r"\s(?:-k|-t|-g|-m|--grep|--filter|--testNamePattern|-run|--lf|--last-failed)(?=[\s=])")
WHOLE = {".", "./", "./...", "tests", "tests/", "test", "test/", "src", "src/", "run", "discover", "check"}


def _parts(command: str) -> list:
    """The simple commands of a line, without heredoc bodies and quoted text (kept after `-c`)."""
    c = re.sub(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", r"\3", command or "", flags=re.S | re.M)
    c = re.sub(r"\b((?:ba|z)?sh\s+-l?c)\s+(['\"])(.*?)\2", r"\1; \3 ;", c, flags=re.S)
    c = re.sub(r"(['\"])(?:\\.|(?!\1).)*\1", "'x'", c, flags=re.S)
    parts = [p.strip() for p in re.split(r"&&|\|\||;|\n|(?<![>&])&(?![>&])", c)]
    return [re.sub(r"^(?:[A-Za-z_]\w*=\S*\s+)+", "", p) for p in parts if p]


def find(command: str, extra: list = ()) -> tuple | None:
    """(kind, scope) of the strongest check in the command, or None. scope: the files or names a
    test run was limited to; an empty list means the whole suite."""
    if MEANT_TO_FAIL.search(command or ""):
        return None
    page = PAGE_CHECK.search(command or "")
    if page:
        return ("page check", []) if page.group(1) == "run" else None
    found = []
    for part in _parts(command):
        head = part.split("|")[0]
        if any(re.search(x, part) for x in extra):
            found.append(("check", part))
        if READERS.search(head) or NOT_A_RUN.search(head) or runs.INSTALL.search(head):
            continue
        if runs.is_test_command(head):
            found.append(("test", head))
            continue
        for kind, rx in KINDS:
            if rx.search(head):
                found.append((kind, head))
                break
    order = ["test", "check", "type check", "lint", "build", "run"]
    if not found:
        return None
    kind, part = min(found, key=lambda f: order.index(f[0]))
    return kind, (_scope(part) if kind == "test" else [])


def comparison(command: str, output: str) -> str | None:
    """What a speed comparison said: ab_run's verdict, "ran" for another tool, None when it is none."""
    if not any(COMPARE.search(p) and not READERS.search(p) for p in _parts(command)):
        return None
    said = COMPARE_VERDICT.findall(output or "")
    return said[-1] if said else "INCONCLUSIVE" if "ab_run.py" in command else "ran"


RUN_END = re.compile(r"^(?:OK\b.*|FAILED \(.*|=*\s*\d+ (?:passed|failed|errors?|skipped).* in [\d.]+s.*|Time: .*|\s+Duration .*)$", re.M)


def last_run_only(command: str, output: str) -> str:
    """One command may run the same tests several times (before, then after a change). Only the
    last run says how the code is now, so drop the output of the earlier ones."""
    tests = [re.sub(r"\s*\d?>.*", "", p.split("|")[0]).strip() for p in _parts(command)
             if runs.is_test_command(p.split("|")[0]) and not READERS.search(p)]
    ends = [m.end() for m in RUN_END.finditer(output or "")]
    if len(tests) > 1 and len(set(tests)) == 1 and len(ends) > 1:
        return output[ends[-2]:]
    return output


def _scope(part: str) -> list:
    part = re.sub(r"\d?>+\s*&?\S+", "", part)
    m = runs.TEST_COMMAND.search(part)
    rest = part[m.end():] if m else ""
    if SELECTOR.search(" " + rest):
        return [rest.strip()]
    return sorted(t for t in rest.split() if not t.startswith("-") and t not in WHOLE)


def verdict(kind: str, exit_code: int | None, output: str) -> str:
    """green | red | error | none. exit_code None: a background run, judged by its output alone."""
    out = output or ""
    if kind == "test":
        return runs.judge(exit_code or 0, out)["result"]
    if kind == "page check":
        said = PAGE_VERDICT.findall(out)
        return "none" if not said else "green" if said[-1] == "PASS" else "red"
    if runs._never_started(exit_code or 0, out):
        return "none"
    if exit_code:
        return "red"
    if kind == "run":
        return "red" if TRACEBACK.search(out) else "green"
    return "red" if CHECK_FAILED.search(out) else "green"


def suggest(root: Path) -> list:
    """The project's own check commands, for the message to Claude."""
    import json
    names = []
    try:
        scripts = json.loads((root / "package.json").read_text()).get("scripts") or {}
        pm = ("pnpm" if (root / "pnpm-lock.yaml").exists() else "yarn" if (root / "yarn.lock").exists()
              else "bun" if (root / "bun.lock").exists() or (root / "bun.lockb").exists() else "npm")
        for s in ("test", "typecheck", "type-check", "lint", "build"):
            if s in scripts and "no test specified" not in str(scripts[s]):
                names.append(f"{pm} test" if s == "test" else f"{pm} run {s}")
    except (OSError, ValueError, AttributeError):
        pass
    try:
        for t in re.findall(r"^(test|check|lint|typecheck):", (root / "Makefile").read_text(), re.M):
            names.append(f"make {t}")
    except OSError:
        pass
    if (root / "go.mod").exists():
        names.append("go test ./...")
    if (root / "Cargo.toml").exists():
        names.append("cargo test")
    if not names:
        found = [f for g in ("test_*.py", "test*/**/test_*.py") for f in list(root.glob(g))[:20]]
        if found:
            try:
                uses_pytest = any(re.search(r"^\s*(?:import|from) pytest\b", f.read_text(errors="replace"), re.M) for f in found)
            except OSError:
                uses_pytest = False
            uses_pytest = uses_pytest or any((root / f).exists() for f in ("conftest.py", "pytest.ini", "tests/conftest.py"))
            names.append("python3 -m pytest" if uses_pytest else "python3 -m unittest")
    return list(dict.fromkeys(names))[:4]
