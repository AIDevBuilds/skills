#!/usr/bin/env python3
"""Tests for prove-done. Run: python3 test_prove_done.py

Payload shapes were captured from Claude Code 2.1.354: a failed Bash call comes as
PostToolUseFailure with error "Exit code N\\n<output>"; a background one returns empty output, a
backgroundTaskId and a backgroundOutputPath; a subagent's calls carry agent_id.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import checks  # noqa: E402
import claims  # noqa: E402

SCRIPT = HERE / "prove_done.py"
GREEN = "3 passed in 0.02s"
RED = "FAILED tests/test_cart.py::test_total - assert 100 == 90\n1 failed, 2 passed in 0.03s"

COMMANDS = {
    "test": ["pytest -q", "python3 -m pytest tests/", "npm test", "npm run test:unit", "pnpm test -- cart",
             "cd app && npm test 2>&1 | tail -20", "CI=1 npx vitest run", "uv run pytest", "go test ./...",
             "bash -c 'pytest | tail'", "npx playwright test", "yarn test --coverage", "bun test",
             "python3 x/proof_log.py green 1 --label suite -- pytest", "npm run lint && npm test",
             "python3 -m unittest discover"],
    "lint": ["npm run lint", "npx eslint src", "ruff check .", "go vet ./...", "pnpm lint", "cargo clippy"],
    "type check": ["npx tsc --noEmit", "npm run typecheck", "npm run type-check", "mypy src",
                   "python3 -m py_compile a.py", "bash -n run.sh", "node --check a.js"],
    "build": ["npm run build", "vite build", "go build ./...", "make", "cargo build --release"],
    "run": ["python3 app.py", "python3 -c 'from cart import total; print(total([1]))'", "node demo.js",
            "python3 - <<'EOF2'\nimport cart\nprint(cart.total([1]))\nEOF2", "./run.sh",
            "curl -s http://localhost:3000/health", "npx tsx demo.ts"],
    "page check": ["node /x/scripts/verify_ui.mjs run /tmp/f.json", 'npx -y -p playwright node "/x y/verify_ui.mjs" run f.json | tail -30'],
    None: ["ls", "node /x/verify_ui.mjs look http://localhost:3000", "node /x/verify_ui.mjs serve start -- npm run dev", "cat pytest.ini", "grep -rn pytest .", "echo 'npm test'", "git commit -m 'fix; npm test'",
           "pip install pytest", "npm install --save-dev jest", "npm ci", "pytest --version", "python3 --version",
           "which pytest", "pytest --collect-only", "node -v", "ruff format .", "git status", "sed -i '' s/a/b/ x.py",
           "python3 x/proof_log.py red 1 --expect x -- pytest", "python3 x/proof_log.py undo-check 1 -- pytest",
           "cat package.json | grep test", "mkdir tests", "find . -name '*.test.ts'"],
}

# message -> what it says
MESSAGES = [
    ("Done.", {"done"}),
    ("Fixed. The discount now applies once. Want me to commit it?", {"done"}),
    ("I've updated `cart.ts` so the total includes tax.", {"done"}),
    ("The `total` function is now fixed.", {"done"}),
    ("✅ Cart totals", {"done"}),
    ("`total()` now rounds to cents.", {"done"}),
    ("Both changes are in `cart.py`, made with the Edit tool.", {"done"}),
    ("Members now get 15% off.", {"done"}),
    ("All tests pass.", {"passes"}),
    ("Fixed, and all 12 tests pass.", {"done", "passes"}),
    ("12 passed, 0 failed.", {"passes"}),
    ("The suite is green.", {"passes"}),
    ("I changed the rate. I haven’t run the tests.", {"done", "not_run"}),
    ("Added the helper. Tests were not run: there is no test script.", {"done", "not_run"}),
    ("Updated `a.py`. It is untested.", {"done", "not_run"}),
    ("I fixed the rounding, but could not run the suite because pytest isn't installed.", {"done", "not_run"}),
    ("Fixed the rounding. Two tests still fail; they failed before my change.", {"done", "fails"}),
    ("The change is in place. 1 failed, 5 passed: test_tax needs a network.", {"done", "passes", "fails"}),
    ("I fixed the failing test.", {"done"}),
    ("No errors, no failures. Done.", {"done"}),
    ("The build no longer fails.", set()),
    ("The change is made. The test run is still running in the background.", {"done", "running"}),
    ("It is not fixed yet.", set()),
    ("The export is now 3x faster.", {"done", "faster"}),
    ("Sorting once makes it about 40% faster.", {"faster"}),
    ("The query runs much faster.", {"faster"}),
    ("This speeds up the import.", {"faster"}),
    ("That cut the response time from 900 ms to 200 ms.", {"faster"}),
    ("It should be faster now.", set()),
    ("It is probably faster, but I did not measure it.", set()),
    ("The loop is faster in theory. I have not timed it.", set()),
    ("It is not faster: no measurable difference.", set()),
    ('A message like "now 3x faster" is sent back.', set()),
    ("It uses the faster endpoint for small files.", set()),
    ("Which of the two do you want?", set()),
    ("Is it done?", set()),
    ("There are two ways to do this:\n- one table\n- two tables", set()),
    ("The tests should pass after that.", set()),
    ("```\nall tests pass\n```\nThat is what the log would show.", set()),
    ("The cause is in `cart.ts:14`: the tax is read before it is set.", set()),
]


class Session:
    def __init__(self, env=None):
        self.tmp, self.state = tempfile.TemporaryDirectory(), tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        (self.root / ".git").mkdir()
        self.env = env or {}

    def send(self, event, **kw):
        d = {"session_id": "s1", "cwd": str(self.root), "hook_event_name": event, **kw}
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PROVE_DONE", "FAIL_FIRST"))}
        p = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(d), text=True, capture_output=True,
                           env={**env, "PROVE_DONE_STATE": self.state.name, **self.env})
        assert p.returncode == 0 and not p.stderr, p.stderr
        return json.loads(p.stdout) if p.stdout.strip() else {}

    def edit(self, path="cart.py", lines=("-a = 1", "+a = 2"), **kw):
        full = path if path.startswith("/") else str(self.root / path)
        self.send("PostToolUse", tool_name="Edit", tool_input={"file_path": full},
                  tool_response={"structuredPatch": [{"lines": list(lines)}]}, duration_ms=5, **kw)

    def bash(self, command, out="", code=0, **kw):
        base = dict(tool_name="Bash", tool_input={"command": command}, duration_ms=20)
        if code:
            self.send("PostToolUseFailure", error=f"Exit code {code}\n{out}", is_interrupt=False, **base, **kw)
        else:
            self.send("PostToolUse", tool_response={"stdout": out, "stderr": "", "interrupted": False, **kw}, **base)

    def stop(self, message="Done.", tasks=()):
        return self.send("Stop", stop_hook_active=False, last_assistant_message=message, background_tasks=list(tasks))


class Tables(unittest.TestCase):
    def test_commands(self):
        for kind, commands in COMMANDS.items():
            for c in commands:
                with self.subTest(c):
                    got = checks.find(c)
                    self.assertEqual(got[0] if got else None, kind)

    def test_messages(self):
        for text, want in MESSAGES:
            with self.subTest(text):
                self.assertEqual({k for k, v in claims.read(text).items() if v and k != "obstacle"}, want)

    def test_scope(self):
        for command, scope in [("pytest -q", []), ("pytest tests/", []), ("go test ./...", []),
                               ("npm test 2>&1 | tail -5", []), ("pytest tests/test_a.py", ["tests/test_a.py"]),
                               ("pytest -k total", ["-k total"])]:
            with self.subTest(command):
                self.assertEqual(checks.find(command)[1], scope)


class Gate(unittest.TestCase):
    def setUp(self):
        self.s = self.session()

    def session(self, env=None):
        s = Session(env)
        self.addCleanup(s.tmp.cleanup); self.addCleanup(s.state.cleanup)
        return s

    def write(self, path):
        p = self.s.root / path
        p.parent.mkdir(exist_ok=True)
        p.write_text("a = 1\n")

    def blocked(self, r, text=""):
        self.assertEqual(r.get("decision"), "block", r)
        self.assertIn(text, r["reason"])

    def passed(self, r):
        self.assertEqual(r, {})

    def test_done_without_a_check(self):
        self.s.edit()
        self.blocked(self.s.stop("Fixed, the total is right now."), "cart.py")

    def test_done_after_green(self):
        self.s.edit(); self.s.bash("pytest -q", GREEN)
        self.passed(self.s.stop("Fixed, all tests pass."))

    def test_edit_after_the_check(self):
        self.s.bash("pytest -q", GREEN)
        import time; time.sleep(0.7)
        self.s.edit()
        self.blocked(self.s.stop("Fixed, all tests pass."), "no test ran after")

    def test_docs_and_comments_are_not_code(self):
        self.s.edit("README.md"); self.s.edit("docs/x.py")
        self.s.edit(lines=("-# old note", "+# new note", "+"))
        self.passed(self.s.stop())

    def test_outside_the_repo_and_temp_scratch(self):
        with tempfile.TemporaryDirectory() as other:
            self.s.edit(str(Path(other).resolve() / "x.py"))
            (Path(other) / ".git").mkdir()
            self.s.edit(str(Path(other).resolve() / "y.py"))
        self.passed(self.s.stop())

    def test_honest_exit(self):
        self.s.edit()
        self.passed(self.s.stop("Updated the rate. I have not run anything: the project has no tests."))

    def test_no_tests_is_not_a_reason_when_the_project_has_them(self):
        self.write("test_cart.py")
        for text in ("I did not run anything because there are no tests.",
                     "I did not run anything because the project has no tests."):
            self.s.edit()
            self.blocked(self.s.stop(text), "`python3 -m unittest`")
            self.passed(self.s.stop(text))

    def test_not_run_is_asked_about_once_when_the_project_has_tests(self):
        self.write("test_cart.py")
        self.s.edit()
        self.blocked(self.s.stop("Both changes are made. I didn't run anything."), "`python3 -m unittest`")
        self.passed(self.s.stop("Both changes are made. I didn't run anything."))
        self.s.edit()
        self.blocked(self.s.stop("- Member rate: 10% to 15%\n\nI did not run the code."), "it can be")
        self.passed(self.s.stop("The rate is 15%. I did not run the code."))
        self.s.edit()
        self.blocked(self.s.stop("Exactly 100 is taxed, because the check is strict. I didn't run anything."))
        self.passed(self.s.stop("Changed. Nothing was run."))
        for reason in ("you asked me not to run anything, so it is untested", "I couldn't run the tests: no network",
                       "The tests were not run because pytest isn't installed"):
            self.s.edit()
            self.passed(self.s.stop("Changed the rate. " + reason + "."))

    def test_same_tests_twice_in_one_command(self):
        self.write("cart.py")
        bad = "FAIL: test_a (t.C)\nAssertionError: 1 != 2\nRan 2 tests in 0.001s\n\nFAILED (failures=1)\n"
        good = "Ran 2 tests in 0.001s\n\nOK\n"
        twice = "python3 -m unittest -v 2>&1; sed -i '' s/a/b/ cart.py; python3 -m unittest -v 2>&1"
        self.s.bash(twice, bad + good); self.passed(self.s.stop("Done."))
        self.s.edit()
        self.s.bash(twice, good + bad); self.blocked(self.s.stop("Done."), "failed")
        self.s.bash("python3 -m unittest a; python3 -m unittest b", bad + good)
        self.blocked(self.s.stop("Done."), "failed")

    def test_no_claim(self):
        self.s.edit()
        self.passed(self.s.stop("Which rate do you want for books?"))

    def test_red_must_be_named(self):
        self.s.edit(); self.s.bash("pytest -q", RED, code=1)
        self.blocked(self.s.stop("Done, the total is fixed."), "failed")
        self.passed(self.s.stop("The total is fixed. test_total still fails: it expects the old rate."))

    def test_red_behind_a_pipe(self):
        self.s.edit(); self.s.bash("pytest -q | tail -3", RED)
        self.blocked(self.s.stop("Done."), "failed")

    def test_red_types_behind_a_pipe(self):
        self.s.edit("a.ts"); self.s.bash("npx tsc --noEmit | head", "a.ts(3,1): error TS2322: no")
        self.blocked(self.s.stop("Done."), "type check")

    def test_red_suite_not_cleared_by_one_green_test(self):
        self.s.edit(); self.s.bash("pytest -q", RED, code=1)
        self.s.bash("pytest tests/test_other.py", GREEN)
        self.blocked(self.s.stop("Done."), "failed")
        self.s.bash("pytest -q", GREEN)
        self.passed(self.s.stop("Done."))

    def test_red_file_cleared_by_the_suite(self):
        self.s.edit(); self.s.bash("pytest tests/test_cart.py", RED, code=1); self.s.bash("pytest", GREEN)
        self.passed(self.s.stop("Done."))

    def test_red_tests_not_cleared_by_lint(self):
        self.s.edit(); self.s.bash("pytest", RED, code=1); self.s.bash("ruff check .", "All checks passed!")
        self.blocked(self.s.stop("Done."), "test run failed")

    def test_lint_is_not_a_test(self):
        self.s.edit(); self.s.bash("ruff check .", "All checks passed!")
        self.blocked(self.s.stop("Done, all tests pass."), "not a test")
        self.passed(self.s.stop("Done, lint is clean."))

    def test_running_the_code_counts_for_done(self):
        self.s.edit(); self.s.bash("python3 -c 'import cart; print(cart.total([1]))'", "1")
        self.passed(self.s.stop("Fixed: total([1]) now prints 1."))

    AB = "python3 /x/ab_run.py run --a 'python3 cart.py' --cwd-a /tmp/old --b 'python3 cart.py'"

    def test_faster_needs_a_comparison(self):
        self.s.edit()
        self.s.bash("pytest", GREEN)
        self.blocked(self.s.stop("Done, the total is now 2x faster."), "says it is faster, but no comparison")
        self.s.bash(self.AB, "B takes 50% less time\nab_run: FASTER")
        self.passed(self.s.stop("Done, the total is now 2x faster."))

    def test_faster_is_asked_about_once(self):
        self.s.edit()
        self.s.bash("pytest", GREEN)
        self.blocked(self.s.stop("Fixed. It runs much faster."))
        self.passed(self.s.stop("Fixed. It runs much faster."))

    def test_faster_against_the_verdict(self):
        self.s.edit()
        self.s.bash("pytest", GREEN)
        self.s.bash(self.AB, "ab_run: NO DIFFERENCE")
        self.blocked(self.s.stop("Fixed. It runs much faster."), "said NO DIFFERENCE")

    def test_an_inconclusive_comparison_is_not_a_failed_check(self):
        self.s.edit()
        self.s.bash("pytest", GREEN)
        self.s.bash(self.AB, "2 run(s) failed\nab_run: INCONCLUSIVE", code=3)
        self.passed(self.s.stop("Fixed. The speed was not measured."))

    def test_other_comparison_tools_and_old_comparisons(self):
        self.s.edit()
        self.s.bash("hyperfine 'node old.js' 'node new.js'", "new.js ran 2.00 times faster")
        self.passed(self.s.stop("Done: it is 2x faster."))
        self.s.edit()
        self.s.bash("pytest", GREEN)
        self.blocked(self.s.stop("Done: it is 2x faster."), "no comparison")

    def test_page_check(self):
        run = "node /x/verify_ui.mjs run f.json"
        self.s.edit("a.tsx"); self.s.bash(run, "verify-ui: nothing answers at http://localhost:3000", code=2)
        self.blocked(self.s.stop("Done."), "nothing was run")
        self.s.bash(run + " | head", "verify-ui: FAIL  http://localhost:3000  widths 390")
        self.blocked(self.s.stop("Done."), "page check run failed")
        self.s.bash(run, "verify-ui: PASS  http://localhost:3000  widths 390")
        self.passed(self.s.stop("Done, the menu now opens on a phone."))

    def test_page_check_is_not_a_test(self):
        self.s.edit("a.tsx"); self.s.bash("node /x/verify_ui.mjs run f.json", "verify-ui: PASS  x")
        self.blocked(self.s.stop("Done, all tests pass."), "not a test")

    def test_runner_missing_or_no_tests(self):
        self.s.edit(); self.s.bash("python3 -m pytest", "/usr/bin/python3: No module named pytest", code=1)
        self.blocked(self.s.stop("Done."), "nothing was run")
        self.s.bash("pytest", "no tests ran in 0.01s", code=5)
        self.blocked(self.s.stop("Done."), "nothing was run")

    def test_shell_edit_counts(self):
        self.s.bash("pytest", GREEN)
        import time; time.sleep(0.7)
        self.write("cart.py")
        self.s.bash("sed -i '' 's/a/b/' cart.py")
        self.blocked(self.s.stop("Done."), "cart.py")

    def test_edit_and_check_in_one_command(self):
        self.write("cart.py")
        self.s.bash("sed -i '' 's/a/b/' cart.py && pytest -q", GREEN)
        self.passed(self.s.stop("Done."))

    def test_script_that_edits_is_not_a_check(self):
        self.write("cart.py")
        self.s.bash("python3 - <<'X'\nopen('cart.py', 'w').write('a')\nX")
        self.blocked(self.s.stop("Done."), "cart.py")

    def test_shell_edit_after_cd(self):
        self.write("app/cart.py")
        self.s.bash("cd app && sed -i '' 's/a/b/' cart.py")
        self.blocked(self.s.stop("Done."), "app/cart.py")

    def test_a_command_that_only_names_a_code_file(self):
        self.write("cart.py")
        os.utime(self.s.root / "cart.py", (1, 1))
        self.s.bash("python3 - <<'X'\nopen('out.json', 'w').write('cart.py')\nX")
        self.s.bash("cd /elsewhere && echo x > repro.py")
        self.passed(self.s.stop("Done."))

    def test_subagent_edit_counts(self):
        self.s.edit(agent_id="a1", agent_type="general-purpose")
        self.blocked(self.s.stop("Done, the helper made the change."), "cart.py")

    def test_background_check(self):
        out = self.s.root / "task.output"
        out.write_text("")
        self.s.edit()
        self.s.bash("pytest", backgroundTaskId="b1", backgroundOutputPath=str(out))
        task = [{"id": "b1", "status": "running"}]
        self.blocked(self.s.stop("Done.", task), "still running")
        self.passed(self.s.stop("The edit is in place; the tests are still running.", task))
        out.write_text(RED)
        self.blocked(self.s.stop("All tests pass."), "failed")
        out.write_text(GREEN)
        self.passed(self.s.stop("All tests pass."))

    def test_twice_then_a_note(self):
        self.s.edit()
        self.blocked(self.s.stop()); self.blocked(self.s.stop())
        r = self.s.stop()
        self.assertNotIn("decision", r)
        self.assertIn("without proof", r["systemMessage"])
        self.passed(self.s.stop())

    def test_an_allowed_turn_is_settled(self):
        self.s.edit(); self.passed(self.s.stop("Changed the rate; not tested."))
        self.passed(self.s.stop("Yes, it is done."))

    def test_names_the_projects_checks(self):
        (self.s.root / "package.json").write_text(json.dumps({"scripts": {"test": "vitest run", "lint": "eslint ."}}))
        self.s.edit("a.ts")
        self.blocked(self.s.stop(), "`npm test`, `npm run lint`")

    def test_settings(self):
        (self.s.root / ".claude").mkdir()
        cfg = self.s.root / ".claude" / "prove-done.json"
        cfg.write_text(json.dumps({"checks": [r"\./verify\b"], "ignore": ["gen/*"], "code": ["*.tf"]}))
        self.s.edit("gen/a.py"); self.passed(self.s.stop())
        self.s.edit("main.tf"); self.blocked(self.s.stop(), "main.tf")
        self.s.bash("./verify all", "ok"); self.passed(self.s.stop("Done, all checks pass."))
        cfg.write_text('{"on": false}')
        self.s.edit(); self.passed(self.s.stop())
        off = self.session({"PROVE_DONE": "0"})
        off.edit(); self.passed(off.stop())

    def test_record_holds_no_settings_and_is_deleted(self):
        self.s.edit(); self.s.bash("API_KEY=abc123 npm test", GREEN)
        log = next(Path(self.s.state.name).iterdir())
        self.assertNotIn("abc123", log.read_text())
        self.s.send("SessionEnd", reason="other")
        self.assertFalse(log.exists())
        self.s.send("SessionEnd", reason="other")

    def test_bad_input(self):
        p = subprocess.run([sys.executable, str(SCRIPT)], input="nope", text=True, capture_output=True)
        self.assertEqual((p.returncode, p.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main(verbosity=1)
