#!/usr/bin/env python3
"""Tests for proof_log.py. Run: python3 test_proof_log.py"""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import proof_log as pl  # noqa: E402

PYTEST_ASSERT = """
tests/test_price.py F                                                    [100%]
    def test_member_discount():
>       assert price(100, member=True) == 90
E       assert 100 == 90
FAILED tests/test_price.py::test_member_discount - assert 100 == 90
1 failed in 0.02s
"""
PYTEST_IMPORT = """
ImportError while importing test module '/r/tests/test_price.py'.
E   ModuleNotFoundError: No module named 'shop.price'
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
"""
PYTEST_NONE = "collected 0 items\n\n============ no tests ran in 0.01s ============\n"
VITEST_ASSERT = """
 FAIL  src/cart.test.ts > cart > applies the member discount
AssertionError: expected 100 to be 90 // Object.is equality
 Test Files  1 failed (1)
"""
VITEST_MISSING_EXPORT = """
 FAIL  src/cart.test.ts > cart > applies the member discount
TypeError: applyDiscount is not a function
"""
JEST_NO_MODULE = "Cannot find module '../src/discount' from 'src/discount.test.js'\n"
GO_UNDEFINED = "# shop [shop.test]\n./price_test.go:9:9: undefined: Discount\nFAIL\tshop [build failed]\n"
GO_ASSERT = "--- FAIL: TestDiscount (0.00s)\n    price_test.go:12: got 100, want 90\nFAIL\n"


class JudgeRed(unittest.TestCase):
    def test_assertion_with_expected_text_is_red(self):
        self.assertTrue(pl.judge_red(1, PYTEST_ASSERT, ["assert 100 == 90"])[0])
        self.assertTrue(pl.judge_red(1, VITEST_ASSERT, ["expected 100 to be 90"])[0])
        self.assertTrue(pl.judge_red(1, GO_ASSERT, ["got 100, want 90"])[0])

    def test_test_name_counts_as_expected_text(self):
        self.assertTrue(pl.judge_red(1, PYTEST_ASSERT, ["test_member_discount"])[0])

    def test_pass_is_not_red(self):
        ok, why = pl.judge_red(0, "1 passed", ["x"])
        self.assertFalse(ok)
        self.assertIn("passed", why)

    def test_import_and_compile_errors_are_not_red(self):
        for out in (PYTEST_IMPORT, VITEST_MISSING_EXPORT, JEST_NO_MODULE, GO_UNDEFINED):
            ok, why = pl.judge_red(1, out, ["discount"])
            self.assertFalse(ok, out)
            self.assertIn("before any assertion", why)

    def test_no_tests_ran_is_not_red(self):
        self.assertFalse(pl.judge_red(5, PYTEST_NONE, ["x"])[0])
        self.assertFalse(pl.judge_red(1, "No tests found, exiting with code 1", ["x"])[0])
        self.assertFalse(pl.judge_red(1, "ok  \tshop\t0.1s [no test files]", ["x"])[0])
        self.assertFalse(pl.judge_red(5, "\nRan 0 tests in 0.000s\n\nNO TESTS RAN", ["x"])[0])

    def test_unittest_assertion_is_red(self):
        out = "FAIL: test_member (test_price.T)\nAssertionError: 100 != 90\nRan 1 test in 0.001s\nFAILED (failures=1)"
        self.assertTrue(pl.judge_red(1, out, ["100 != 90"])[0])

    def test_wrong_failure_is_not_red(self):
        ok, why = pl.judge_red(1, PYTEST_ASSERT, ["assert 100 == 95"])
        self.assertFalse(ok)
        self.assertIn("another reason", why)

    def test_expected_error_text_is_allowed(self):
        out = "E   ImportError: plugin 'csv' is not installed\nFAILED test_plugins.py::test_missing_plugin"
        self.assertTrue(pl.judge_red(1, out, ["ImportError: plugin 'csv' is not installed"])[0])

    def test_timeout_and_missing_command(self):
        self.assertFalse(pl.judge_red(124, "", ["x"])[0])
        self.assertFalse(pl.judge_red(127, "", ["x"])[0])


class JudgeGreen(unittest.TestCase):
    def test_green(self):
        self.assertTrue(pl.judge_green(0, "3 passed in 0.1s")[0])
        self.assertFalse(pl.judge_green(1, "1 failed")[0])
        self.assertFalse(pl.judge_green(0, PYTEST_NONE)[0])

    def test_error_hidden_by_a_pipe_is_not_green(self):
        for out in ["1 error in 0.05s", "=============== 1 error in 0.03s ===============",
                    "2 passed, 1 warning, 2 errors in 62.10s (0:01:02)", PYTEST_IMPORT,
                    "collected 0 items / 1 error\n" + PYTEST_IMPORT]:
            ok, why = pl.judge_green(0, out)
            self.assertFalse(ok, out)
            self.assertIn("pipe", why, out)

    def test_failure_hidden_by_a_pipe_is_not_green(self):
        for out in [PYTEST_ASSERT, "1 failed, 2 passed in 0.03s", "=== 1 failed, 1 error in 0.10s ===",
                    "Ran 2 tests in 0.001s\n\nFAILED (failures=1)", "FAILED (errors=1)",
                    "FAILED (failures=1, errors=2)", VITEST_ASSERT, "      Tests  1 failed | 2 passed (3)",
                    "Tests:       1 failed, 2 passed, 3 total", "Test Suites: 1 failed, 1 total\nTests:       0 total",
                    GO_ASSERT, GO_UNDEFINED, "FAIL", "test result: FAILED. 1 passed; 1 failed; 0 ignored"]:
            ok, why = pl.judge_green(0, out)
            self.assertFalse(ok, out)
            self.assertIn("pipe", why, out)

    def test_missing_runner_hidden_by_a_pipe_is_not_green(self):
        for out in ["zsh:1: command not found: pytest", "bash: line 1: pytest: command not found\n",
                    "sh: 1: pytest: not found", "/usr/bin/python3: No module named pytest"]:
            ok, why = pl.judge_green(0, out)
            self.assertFalse(ok, out)
            self.assertIn("not found", why)

    def test_passing_output_that_mentions_failures_is_green(self):
        for out in ["2 failed logins blocked\n3 passed in 0.01s", "fixed 2 errors in 3s\n3 passed in 0.01s",
                    "3 passed, 1 xfailed in 0.02s", "Tests:       3 passed, 3 total",
                    " Test Files  1 passed (1)\n      Tests  3 passed (3)", "ok  \tshop\t0.1s",
                    "Ran 3 tests in 0.001s\n\nOK (expected failures=1)",
                    "bash: line 1: nvm: command not found\n3 passed in 0.01s",
                    "test result: ok. 3 passed; 0 failed; 0 ignored"]:
            self.assertTrue(pl.judge_green(0, out)[0], out)


class Excerpt(unittest.TestCase):
    def test_excerpt_centres_on_the_anchor(self):
        out = "\n".join(f"line {i}" for i in range(100)) + "\nassert 100 == 90\n" + "tail\n" * 50
        ex = pl.excerpt(out, ["assert 100 == 90"])
        self.assertIn("assert 100 == 90", ex)
        self.assertLessEqual(len(ex.splitlines()), pl.EXCERPT_LINES)


@contextlib.contextmanager
def scratch_repo():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as st:
        root = Path(d)
        env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        old_env = {k: os.environ.get(k) for k in list(env) + ["PROVE_BUILD_STATE"]}
        os.environ.update(env)
        os.environ["PROVE_BUILD_STATE"] = st
        git = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True)
        git("init", "-q")
        git("config", "commit.gpgsign", "false")
        (root / "price.py").write_text("def price(amount, member=False):\n    return amount\n")
        (root / "check_price.py").write_text("from price import price\n")
        git("add", ".")
        git("commit", "-q", "-m", "base")
        old_cwd = os.getcwd()
        os.chdir(root)
        try:
            yield root
        finally:
            os.chdir(old_cwd)
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def call(*args: str) -> tuple[int, str]:
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        try:
            code = pl.main(list(args))
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 2
    return code, buf.getvalue() + err.getvalue()


CHECK = [sys.executable, "check_price.py"]
TEST_BODY = ("from price import price\n"
             "got = price(100, member=True)\n"
             "assert got == 90, f'member price: expected 90, got {got}'\n"
             "print('1 passed')\n")


class Loop(unittest.TestCase):
    def test_full_slice(self):
        with scratch_repo() as root:
            self.assertEqual(call("start", "1", "--name", "member discount")[0], 0)
            (root / "check_price.py").write_text(TEST_BODY)
            code, out = call("red", "1", "--expect", "expected 90, got 100", "--", *CHECK)
            self.assertEqual(code, 0, out)
            self.assertIn("RED", out)
            (root / "price.py").write_text(
                "def price(amount, member=False):\n    return amount * 0.9 if member else amount\n")
            self.assertEqual(call("green", "1", "--", *CHECK)[0], 0)
            code, out = call("undo-check", "1", "--files", "price.py", "--", *CHECK)
            self.assertEqual(code, 0, out)
            self.assertIn("PROVEN", out)
            self.assertIn("0.9", (root / "price.py").read_text())  # restored
            code, out = call("report")
            self.assertIn("| 1 | member discount | yes | yes | - | yes |", out)

    def test_undo_check_flags_a_test_that_passes_by_construction(self):
        with scratch_repo() as root:
            call("start", "1", "--name", "tautology")
            (root / "check_price.py").write_text(
                "from price import price\nassert price(100) == price(100)\nprint('1 passed')\n")
            (root / "price.py").write_text("def price(amount, member=False):\n    return amount + 0\n")
            code, out = call("undo-check", "1", "--files", "price.py", "--", *CHECK)
            self.assertEqual(code, 1)
            self.assertIn("STILL GREEN", out)
            self.assertIn("+ 0", (root / "price.py").read_text())

    def test_undo_check_removes_and_restores_a_new_file(self):
        with scratch_repo() as root:
            call("start", "1", "--name", "new module")
            (root / "check_price.py").write_text("import tax\nassert tax.rate() == 0.2\nprint('1 passed')\n")
            (root / "tax.py").write_text("def rate():\n    return 0.2\n")
            code, out = call("undo-check", "1", "--files", "tax.py", "--", *CHECK)
            self.assertEqual(code, 0, out)
            self.assertTrue((root / "tax.py").exists())

    def test_undo_check_uses_the_slice_start_not_head(self):
        with scratch_repo() as root:
            # Slice 1 is uncommitted; slice 2 builds on it. Undoing slice 2 must keep slice 1.
            (root / "price.py").write_text(
                "def price(amount, member=False, vip=False):\n    return amount * 0.9 if member else amount\n")
            call("start", "2", "--name", "vip discount")
            (root / "check_price.py").write_text(
                "from price import price\n"
                "assert price(100, member=True) == 90, 'member broken'\n"
                "assert price(100, vip=True) == 80, 'vip broken'\n"
                "print('1 passed')\n")
            code, out = call("undo-check", "2", "--files", "price.py", "--", *CHECK)
            self.assertEqual(code, 2, out)  # price.py not changed since slice 2 started
            self.assertIn("nothing to undo", out)
            (root / "price.py").write_text(
                "def price(amount, member=False, vip=False):\n"
                "    return amount * 0.8 if vip else amount * 0.9 if member else amount\n")
            code, out = call("undo-check", "2", "--files", "price.py", "--", *CHECK)
            self.assertEqual(code, 0, out)
            self.assertIn("vip broken", out)  # slice 1's member rule was kept
            self.assertNotIn("member broken", out)

    def test_unknown_slice_and_missing_command(self):
        with scratch_repo():
            self.assertEqual(call("red", "9", "--expect", "x", "--", *CHECK)[0], 2)
            self.assertEqual(call("green", "1")[0], 2)

    def test_green_through_a_pipe_reads_the_output(self):
        with scratch_repo():
            call("start", "1", "--name", "piped")
            code, out = call("green", "1", "--", "sh", "-c", "(echo '1 error in 0.05s'; exit 2) | tail -1")
            self.assertEqual(code, 1, out)
            self.assertIn("NOT GREEN", out)
            self.assertIn("| 1 | piped | - | NO |", call("report")[1])
            code, out = call("green", "1", "--", "sh", "-c", "echo '3 passed in 0.05s' | tail -1")
            self.assertEqual(code, 0, out)

    def test_command_as_one_string_is_split(self):
        with scratch_repo() as root:
            call("start", "1", "--name", "one string")
            (root / "check_price.py").write_text(TEST_BODY)
            code, out = call("red", "1", "--expect", "expected 90, got 100", "--", " ".join(CHECK))
            self.assertEqual(code, 0, out)

    def test_reset_prints_the_report_first(self):
        with scratch_repo():
            call("start", "1", "--name", "kept in the report")
            code, out = call("reset")
            self.assertEqual(code, 0)
            self.assertIn("| 1 | kept in the report |", out)
            self.assertIn("no slices recorded", call("report")[1])

    def test_start_twice_needs_force(self):
        with scratch_repo():
            self.assertEqual(call("start", "1", "--name", "a")[0], 0)
            self.assertEqual(call("start", "1", "--name", "a")[0], 2)
            self.assertEqual(call("start", "1", "--name", "a", "--force")[0], 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
