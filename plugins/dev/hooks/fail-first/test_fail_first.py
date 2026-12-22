#!/usr/bin/env python3
"""Tests for fail-first. Run: python3 test_fail_first.py

Payload shapes follow what Claude Code sends: PostToolUse carries tool_response {stdout, stderr,
interrupted}; a failed Bash call comes as PostToolUseFailure with error "Exit code N\\n<output>".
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
import fail_first as ff  # noqa: E402
import runs  # noqa: E402

SCRIPT = HERE / "fail_first.py"

PYTEST_RED = """tests/test_pricing.py F
E       assert 100 == 90
FAILED tests/test_pricing.py::test_members_pay_ninety - assert 100 == 90
1 failed, 2 passed in 0.03s"""
PYTEST_IMPORT = """ImportError while importing test module 'tests/test_pricing.py'.
E   ModuleNotFoundError: No module named 'shop.pricing'
1 error during collection"""
# Real pytest 9 output, shortened. Without -q it also says "collected 0 items / 1 error".
PYTEST_COLLECT = """collected 0 items / 1 error
_________________________ ERROR collecting test_imp.py _________________________
E   ModuleNotFoundError: No module named 'shop'
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.03s ==============================="""
PYTEST_SYNTAX = """E     File "/x/test_syn.py", line 1
E       def test_a()
E                   ^
E   SyntaxError: expected ':'
1 error in 0.05s"""
PYTEST_SYNTAX_ASSERT = """E     File "/x/test_syn.py", line 2
E       assert f( ==
E                 ^^
E   SyntaxError: invalid syntax
1 error in 0.06s"""
UNITTEST_GREEN = "...\n----------------------------------------------------------------------\nRan 3 tests in 0.001s\n\nOK"


class Repo:
    """A scratch repo, a state folder, and a way to send payloads to the hook."""

    def __init__(self, on: bool = True, env_on: bool = False):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".git").mkdir()
        (self.root / "shop").mkdir()
        (self.root / "tests").mkdir()
        (self.root / "shop" / "pricing.py").write_text("def total(items):\n    return sum(items)\n")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("FAIL_FIRST")}
        self.env["FAIL_FIRST_STATE"] = self.state.name
        if on:
            (self.root / ".claude").mkdir()
            (self.root / ".claude" / "fail-first.json").write_text('{"on": true}')
        if env_on:
            self.env["FAIL_FIRST"] = "1"
        self.sid = "s1"

    def send(self, payload: dict) -> dict | None:
        payload = {"session_id": self.sid, "cwd": str(self.root), **payload}
        r = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(payload),
                           capture_output=True, text=True, env=self.env)
        assert r.returncode == 0, r.stderr
        assert "internal error" not in r.stderr, r.stderr
        return json.loads(r.stdout) if r.stdout.strip() else None

    def edit(self, path, old="return sum(items)", new="return sum(items) or 0"):
        return self.send({"hook_event_name": "PreToolUse", "tool_name": "Edit",
                          "tool_input": {"file_path": str(self.root / path), "old_string": old, "new_string": new}})

    def write(self, path, content):
        return self.send({"hook_event_name": "PreToolUse", "tool_name": "Write",
                          "tool_input": {"file_path": str(self.root / path), "content": content}})

    def bash(self, command):
        return self.send({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}})

    def ran(self, command, exit_code, output):
        if exit_code == 0:
            return self.send({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                              "tool_response": {"stdout": output, "stderr": "", "interrupted": False}})
        return self.send({"hook_event_name": "PostToolUseFailure", "tool_name": "Bash",
                          "tool_input": {"command": command}, "error": f"Exit code {exit_code}\n{output}",
                          "is_interrupt": False})


def decision(out):
    return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")


def context(out):
    return (out or {}).get("hookSpecificOutput", {}).get("additionalContext", "")


class OnOff(unittest.TestCase):
    def test_off_by_default(self):
        self.assertIsNone(Repo(on=False).edit("shop/pricing.py"))

    def test_on_by_repo_file_or_env(self):
        self.assertEqual(decision(Repo(on=True).edit("shop/pricing.py")), "deny")
        self.assertEqual(decision(Repo(on=False, env_on=True).edit("shop/pricing.py")), "deny")

    def test_env_zero_beats_the_repo_file(self):
        r = Repo(on=True)
        r.env["FAIL_FIRST"] = "0"
        self.assertIsNone(r.edit("shop/pricing.py"))


class Gate(unittest.TestCase):
    def test_no_run_blocks_source_only(self):
        r = Repo()
        out = r.edit("shop/pricing.py")
        self.assertEqual(decision(out), "deny")
        self.assertIn("no test has run", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(r.edit("tests/test_pricing.py"))
        self.assertIsNone(r.write("README.md", "# shop"))
        self.assertIsNone(r.write("docs/notes.py", "x = 1"))
        self.assertIsNone(r.edit("/tmp/elsewhere/thing.py"))

    def test_red_run_allows_the_edit(self):
        r = Repo()
        r.ran("python -m pytest tests -q", 1, PYTEST_RED)
        self.assertIsNone(r.edit("shop/pricing.py", new="if member:\n    return 90"))

    def test_red_run_naming_other_tests_warns(self):
        r = Repo()
        (r.root / "shop" / "currency.py").write_text("def convert(a):\n    return a\n")
        r.ran("pytest", 1, PYTEST_RED)
        out = r.edit("shop/currency.py", old="return a", new="return round(a, 2)")
        self.assertIsNone(decision(out))
        self.assertIn("do not name shop/currency.py", context(out))

    def test_setup_error_warns_and_allows(self):
        r = Repo()
        r.ran("pytest", 2, PYTEST_IMPORT)
        out = r.edit("shop/pricing.py")
        self.assertIsNone(decision(out))
        self.assertIn("before any assertion", context(out))

    def test_green_blocks_new_branch_and_function(self):
        r = Repo()
        r.ran("python3 -m unittest discover -s tests", 0, UNITTEST_GREEN)
        out = r.edit("shop/pricing.py", old="return sum(items)",
                     new="if not items:\n        return 0\n    return sum(items)")
        self.assertEqual(decision(out), "deny")
        self.assertIn("a new branch", out["hookSpecificOutput"]["permissionDecisionReason"])
        out = r.edit("shop/pricing.py", old="return sum(items)",
                     new="return sum(items)\n\ndef discount(x):\n    return x")
        self.assertIn("a new function", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_green_allows_a_refactor(self):
        r = Repo()
        r.ran("pytest", 0, "3 passed in 0.01s")
        self.assertIsNone(r.edit("shop/pricing.py", old="def total(items):\n    return sum(items)",
                                 new="def total(line_items):\n    return sum(line_items)"))
        # moving a branch is not adding one
        self.assertIsNone(r.edit("shop/pricing.py", old="if a:\n    x()\nif b:\n    y()",
                                 new="if b:\n    y()\nif a:\n    x()"))

    def test_green_ignores_branch_words_in_strings_and_comments(self):
        r = Repo()
        r.ran("pytest", 0, "3 passed")
        self.assertIsNone(r.edit("shop/pricing.py", old='msg = "total"',
                                 new='msg = "total if any, else zero"  \n# if this changes, update docs'))

    def test_green_write_new_file_blocks_existing_rewrite_judged(self):
        r = Repo()
        r.ran("pytest", 0, "3 passed")
        self.assertEqual(decision(r.write("shop/tax.py", "RATE = 0.2\n")), "deny")
        self.assertIsNone(r.write("shop/pricing.py", "def total(lines):\n    return sum(lines)\n"))
        self.assertEqual(decision(r.write("shop/pricing.py",
                                          "def total(items):\n    if items:\n        return sum(items)\n    return 0\n")), "deny")

    def test_run_with_no_tests_blocks(self):
        r = Repo()
        r.ran("pytest -k nothing", 5, "collected 0 items\n\nno tests ran in 0.01s")
        self.assertIn("ran no tests", decision(r.edit("shop/pricing.py")) and
                      r.edit("shop/pricing.py")["hookSpecificOutput"]["permissionDecisionReason"])

    def test_missing_runner_blocks(self):
        r = Repo()
        r.ran("pytest", 127, "(eval):1: command not found: pytest")
        out = r.edit("shop/pricing.py")
        self.assertEqual(decision(out), "deny")
        self.assertIn("not found", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_piped_import_error_warns_and_allows(self):
        r = Repo()
        r.ran("pytest | tail -5", 0, PYTEST_COLLECT)
        out = r.edit("shop/pricing.py", new="if member:\n    return 90")
        self.assertIsNone(decision(out))
        self.assertIn("before any assertion", context(out))

    def test_new_test_then_red_then_green_then_new_behaviour_needs_red_again(self):
        r = Repo()
        r.ran("pytest", 1, PYTEST_RED)
        self.assertIsNone(r.edit("shop/pricing.py", new="if member:\n    return 90"))
        r.ran("pytest", 0, "3 passed")
        self.assertEqual(decision(r.edit("shop/pricing.py", new="if vip:\n    return 80")), "deny")
        r.ran("pytest", 1, PYTEST_RED.replace("ninety", "vip_eighty"))
        self.assertIsNone(r.edit("shop/pricing.py", new="if vip:\n    return 80"))

    def test_session_start_clears(self):
        r = Repo()
        r.ran("pytest", 1, PYTEST_RED)
        r.send({"hook_event_name": "SessionStart", "source": "clear"})
        self.assertEqual(decision(r.edit("shop/pricing.py")), "deny")

    def test_sessions_are_separate(self):
        r = Repo()
        r.ran("pytest", 1, PYTEST_RED)
        r.sid = "s2"
        self.assertEqual(decision(r.edit("shop/pricing.py")), "deny")


class ShellWrites(unittest.TestCase):
    def test_shell_writes_to_source_are_blocked(self):
        r = Repo()
        for cmd in ["sed -i '' 's/sum/total/' shop/pricing.py",
                    "sed -i 's/a/b/' shop/pricing.py",
                    "perl -pi -e 's/a/b/' shop/pricing.py",
                    "echo 'x = 1' >> shop/pricing.py",
                    "cat > shop/tax.py <<'EOF'\nRATE = 0.2\nEOF",
                    "printf 'x' | tee shop/pricing.py",
                    "python3 - <<'E'\np='shop/pricing.py'\ns=open(p).read()\nopen(p,'w').write(s.replace('a','b'))\nE",
                    "python3 -c \"import pathlib; pathlib.Path('shop/pricing.py').write_text('x')\"",
                    "node -e \"require('fs').writeFileSync('shop/pricing.js', 'x')\""]:
            self.assertEqual(decision(r.bash(cmd)), "deny", cmd)

    def test_other_shell_writes_pass(self):
        r = Repo()
        for cmd in ["pytest > out.txt", "echo hi >&2", "echo note >> README.md",
                    "cat > tests/test_tax.py <<'EOF'\nimport shop\nEOF", "sed 's/a/b/' shop/pricing.py",
                    "python3 -m unittest 2>/dev/null", "ls shop > /dev/null",
                    "python3 -c \"print(open('shop/pricing.py').read())\"",
                    "python3 proof_log.py undo-check 1 --files shop/pricing.py -- python3 -m unittest",
                    "python3 - <<'E'\nopen('tests/test_tax.py','w').write('x')\nE"]:
            self.assertIsNone(r.bash(cmd), cmd)

    def test_shell_targets(self):
        self.assertEqual(ff.shell_targets("cat > a.py <<'EOF'\nx > y.py\nEOF"), ["a.py"])
        self.assertEqual(ff.shell_targets("echo 'a > b.py'"), [])


class Judge(unittest.TestCase):
    def test_results(self):
        self.assertEqual(runs.judge(1, PYTEST_RED)["result"], "red")
        self.assertEqual(runs.judge(1, PYTEST_RED)["failing"], ["tests/test_pricing.py::test_members_pay_ninety"])
        self.assertEqual(runs.judge(2, PYTEST_IMPORT)["result"], "error")
        self.assertEqual(runs.judge(0, UNITTEST_GREEN)["result"], "green")
        self.assertEqual(runs.judge(5, "no tests ran in 0.01s")["result"], "none")

    def test_pipe_hides_exit_code(self):
        self.assertEqual(runs.judge(0, "FAILED tests/t.py::t - x\n1 failed, 2 passed")["result"], "red")

    def test_other_runners(self):
        self.assertEqual(runs.judge(1, "FAIL: test_x (tests.test_p.T)\nAssertionError: 1 != 2\nFAILED (failures=1)")["failing"],
                         ["test_x (tests.test_p.T)"])
        vitest = " FAIL  src/cart.test.ts > cart > member discount\nAssertionError: expected 100 to be 90\n Tests  1 failed | 2 passed (3)"
        self.assertEqual(runs.judge(1, vitest)["result"], "red")
        self.assertEqual(runs.judge(1, "--- FAIL: TestDiscount (0.00s)\n    got 100, want 90\nFAIL")["failing"], ["TestDiscount"])
        self.assertEqual(runs.judge(1, "./p_test.go:9: undefined: Discount\nFAIL\tshop [build failed]")["result"], "error")
        self.assertEqual(runs.judge(1, "Tests:       1 failed, 2 passed, 3 total")["result"], "red")

    def test_piped_errors_are_not_green(self):
        for out in ["ModuleNotFoundError: No module named 'shop'\n1 error in 0.05s",
                    "=============== 1 error in 0.03s ===============",
                    "2 passed, 1 warning, 2 errors in 62.10s (0:01:02)",
                    PYTEST_COLLECT, PYTEST_IMPORT]:
            self.assertEqual(runs.judge(0, out)["result"], "error", out)
        # one real failure beside an error is still red
        self.assertEqual(runs.judge(0, "1 failed, 1 error in 0.10s")["result"], "red")
        # a passing run that only prints about errors stays green
        self.assertEqual(runs.judge(0, "fixed 2 errors in 3s\n3 passed in 0.01s")["result"], "green")

    def test_collection_error_is_not_an_empty_run(self):
        self.assertEqual(runs.judge(2, PYTEST_COLLECT)["result"], "error")

    def test_syntax_error_is_not_red(self):
        unittest_syntax = ("  File \"/x/test_syn.py\", line 1\n    def test_a()\n                ^\n"
                           "SyntaxError: expected ':'\nRan 1 test in 0.000s\n\nFAILED (errors=1)")
        jest = ("FAIL src/cart.test.js\n  SyntaxError: /x/cart.test.js: Unexpected token, expected \",\" (3:4)\n"
                "Test Suites: 1 failed, 1 total\nTests:       0 total")
        for out in [PYTEST_SYNTAX, PYTEST_SYNTAX_ASSERT, unittest_syntax, jest]:
            self.assertEqual(runs.judge(1, out)["result"], "error", out)

    def test_quoted_assert_line_is_not_an_assertion_failure(self):
        out = (">       assert total(1) == 2\nE       NameError: name 'total' is not defined\n"
               "FAILED test_n.py::test_a - NameError: name 'total' is not defined\n1 failed in 0.02s")
        self.assertEqual(runs.judge(1, out)["result"], "error")

    def test_assertion_failure_beside_a_setup_error_is_red(self):
        for shown in ["E       assert 1 == 2", "/x/test_r.py:2: assert 1 == 2",
                      "FAILED test_r.py::test_a - assert 1 == 2", "E       AssertionError: wrong total",
                      "AssertionError: expected 100 to be 90", "    expect(received).toBe(expected)",
                      "--- FAIL: TestDiscount (0.00s)\n    expected 90, got 100"]:
            out = f"ImportError: cannot import name 'x'\n{shown}\n1 failed, 1 passed"
            self.assertEqual(runs.judge(1, out)["result"], "red", shown)

    def test_missing_runner_ran_no_tests(self):
        missing = ["zsh:1: command not found: pytest", "(eval):1: command not found: pytest",
                   "bash: line 1: pytest: command not found", "sh: 1: pytest: not found",
                   "/usr/bin/python3: No module named pytest"]
        for out in missing:
            self.assertEqual(runs.judge(127, out)["result"], "none", out)
            self.assertEqual(runs.judge(0, out + "\n")["result"], "none", out)  # `pytest | tail`
            self.assertEqual(runs.judge(1, "Exit code 1\n" + out)["result"], "none", out)
        # tests that did run count, whatever another command in the line did
        self.assertEqual(runs.judge(0, missing[0] + "\n3 passed in 0.01s")["result"], "green")
        self.assertEqual(runs.judge(127, "1 failed in 0.01s\n" + missing[0])["result"], "red")

    def test_test_commands(self):
        for c in ["pytest -q", "python3 -m pytest tests", "python -m unittest discover", "npx vitest run x",
                  "npx jest src", "go test ./... -count=1", "npm test", "pnpm run test:unit", "make test",
                  "cd app && cargo test", "uv run pytest", "pip install pytest && pytest"]:
            self.assertTrue(runs.is_test_command(c), c)
        for c in ["pip install pytest", "npm install jest", "ls tests", "cat tests/test_x.py", "git status",
                  "echo pytest-style"]:
            self.assertFalse(runs.is_test_command(c), c)

    def test_settings_are_not_stored(self):
        self.assertEqual(runs.strip_settings("API_KEY=abc123 DEBUG=1 pytest -q"), "pytest -q")
        self.assertEqual(runs.strip_settings("cd x && TOKEN='a b' npm test"), "cd x && npm test")


if __name__ == "__main__":
    import warnings
    warnings.simplefilter("ignore", ResourceWarning)
    unittest.main(verbosity=1)
