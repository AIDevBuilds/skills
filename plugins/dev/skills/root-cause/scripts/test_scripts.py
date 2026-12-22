#!/usr/bin/env python3
"""Tests for run_n.py and find_polluter.py. Run: python3 test_scripts.py"""
from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import find_polluter as fp  # noqa: E402
import run_n  # noqa: E402


def capture(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = fn(*args)
    return code, out.getvalue()


class RunN(unittest.TestCase):
    def test_all_pass(self):
        code, out = capture(run_n.main, ["-n", "5", "--", sys.executable, "-c", "pass"])
        self.assertEqual(code, 0)
        self.assertIn(".....", out)
        self.assertIn("0 of 5 runs failed (0%)", out)

    def test_counts_failures_and_shows_first(self):
        with tempfile.TemporaryDirectory() as d:
            counter = Path(d) / "n"
            script = (f"import pathlib,sys;p=pathlib.Path({str(counter)!r});n=int(p.read_text() or 0) if p.exists() else 0;"
                      "p.write_text(str(n+1));print('run',n);sys.exit(1 if n%2 else 0)")
            code, out = capture(run_n.main, ["-n", "6", "--", sys.executable, "-c", script])
        self.assertEqual(code, 1)
        self.assertIn(".F.F.F", out)
        self.assertIn("3 of 6 runs failed (50%)", out)
        self.assertIn("run 1", out)

    def test_stop_on_fail(self):
        code, out = capture(run_n.main, ["-n", "9", "--stop-on-fail", "--", sys.executable, "-c", "raise SystemExit(3)"])
        self.assertEqual(code, 1)
        self.assertIn("1 of 1 runs failed", out)

    def test_command_as_one_string_and_usage(self):
        self.assertEqual(capture(run_n.main, ["-n", "2", "--", f"{sys.executable} -c pass"])[0], 0)
        self.assertEqual(capture(run_n.main, ["-n", "2"])[0], 2)


class Polluter(unittest.TestCase):
    def fake(self, polluter, target="t_target", target_fails_alone=False):
        def passes(tests):
            if target_fails_alone and tests == [target]:
                return False
            before = tests[: tests.index(target)] if target in tests else tests
            return polluter not in before
        return passes

    def test_finds_the_polluter(self):
        cands = [f"t{i}" for i in range(13)]
        for p in ("t0", "t6", "t12"):
            found, log = fp.search(cands, "t_target", self.fake(p))
            self.assertEqual(found, p)
            self.assertLessEqual(len(log), 8)  # about log2(13) + 3

    def test_target_failing_alone(self):
        found, log = fp.search(["a", "b"], "t_target", self.fake("a", target_fails_alone=True))
        self.assertIsNone(found)
        self.assertEqual(log, ["FAIL: the target alone"])

    def test_no_polluter(self):
        found, _ = fp.search(["a", "b", "c"], "t_target", self.fake("zzz"))
        self.assertIsNone(found)

    def test_end_to_end_with_real_files(self):
        with tempfile.TemporaryDirectory() as d:
            flag = Path(d) / "dirty"
            def mk(name, body):
                (Path(d) / name).write_text(body)
                return str(Path(d) / name)
            clean = mk("clean.py", "pass\n")
            dirty = mk("dirty.py", f"open({str(flag)!r}, 'w').write('x')\n")
            target = mk("target.py", f"import os,sys\nsys.exit(1 if os.path.exists({str(flag)!r}) else 0)\n")
            reset = f"rm -f {flag}"
            cmd = f"{reset}; for t in {{tests}}; do {sys.executable} $t || exit 1; done"
            code, out = capture(fp.main, ["--target", target, "--cmd", cmd, "--candidates", clean, dirty, clean])
        self.assertEqual(code, 0, out)
        self.assertIn(f"POLLUTER: {dirty}", out)

    def test_usage(self):
        self.assertEqual(capture(fp.main, ["--target", "t", "--cmd", "pytest", "--candidates", "a"])[0], 2)
        self.assertEqual(capture(fp.main, ["--target", "t", "--cmd", "pytest {tests}"])[0], 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
