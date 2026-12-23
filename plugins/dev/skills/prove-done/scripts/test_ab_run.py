"""Tests for ab_run.py. Run: python3 test_ab_run.py"""
from __future__ import annotations

import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ab_run  # noqa: E402

PY = f'"{sys.executable}" -c'


def runs(*seconds, why=""):
    return [{"s": s, "why": why, "size": 1, "hash": "x"} for s in seconds]


class Verdict(unittest.TestCase):
    def word(self, a, b):
        return ab_run.verdict(a, b)[0]

    def test_clear_gap(self):
        old, new = runs(2.0, 2.1, 2.2, 1.9, 2.05), runs(1.0, 1.1, 1.05, 0.9, 0.95)
        self.assertEqual(self.word(old, new), "FASTER")
        self.assertEqual(self.word(new, old), "SLOWER")

    def test_overlap_is_no_difference(self):
        self.assertEqual(self.word(runs(1.0, 1.3, 0.9, 1.2, 1.1), runs(0.95, 1.25, 0.85, 1.15, 1.05)), "NO DIFFERENCE")

    def test_a_gap_under_two_percent_is_no_difference(self):
        self.assertEqual(self.word(runs(1.000, 1.001, 1.002, 1.003, 1.004), runs(0.990, 0.991, 0.992, 0.993, 0.994)), "NO DIFFERENCE")

    def test_too_few_runs(self):
        word, why = ab_run.verdict(runs(2.0), runs(1.0))
        self.assertEqual(word, "INCONCLUSIVE")
        self.assertIn("1 run(s) a side", why)

    def test_a_failed_run_gives_no_verdict(self):
        word, why = ab_run.verdict(runs(2, 2.1, 2.2, 2.3, 2.4), runs(0.1, 0.1, 0.1, 0.1) + runs(0.1, why="exit code 1"))
        self.assertEqual(word, "INCONCLUSIVE")
        self.assertIn("side B: exit code 1", why)

    def test_p_value(self):
        self.assertAlmostEqual(ab_run.p_value([1, 2, 3, 4, 5], [6, 7, 8, 9, 10]), 2 / 252)
        self.assertAlmostEqual(ab_run.p_value([1, 4, 5], [2, 3, 6]), 1.0)
        self.assertGreater(ab_run.p_value([1.0] * 7, [1.0] * 7), 0.9)  # ties
        self.assertLess(ab_run.p_value([x / 10 for x in range(25)], [5 + x / 10 for x in range(25)]), 0.001)


class Cli(unittest.TestCase):
    def cli(self, *args):
        p = subprocess.run([sys.executable, str(HERE / "ab_run.py"), "run", *args], capture_output=True, text=True, timeout=60)
        return p.returncode, p.stderr + p.stdout

    def test_faster(self):
        code, out = self.cli("--a", "sleep 0.25", "--b", "sleep 0.05", "--runs", "5", "--warmup", "0")
        self.assertEqual(code, 0, out)
        self.assertTrue(out.strip().endswith("ab_run: FASTER"), out)
        self.assertIn("both print nothing", out)

    def test_early_error_does_not_win(self):
        code, out = self.cli("--a", f"{PY} 'print(1)'", "--b", f"{PY} 'raise SystemExit(\"no database\")'")
        self.assertEqual(code, 3, out)
        self.assertIn("no database", out)
        self.assertIn("ab_run: INCONCLUSIVE", out)

    def test_different_output_is_reported(self):
        code, out = self.cli("--a", "echo one two", "--b", "echo", "--runs", "5")
        self.assertIn("output: differs (A 8 bytes, B 1 bytes)", out)

    def test_same_command_is_refused(self):
        self.assertEqual(self.cli("--a", "true", "--b", "true")[0], 2)

    def test_timeout_stops_the_whole_tree(self):
        start = time.time()
        code, out = self.cli("--a", "sleep 30 & sleep 30", "--b", "true", "--timeout", "0.5")
        self.assertEqual(code, 3, out)
        self.assertLess(time.time() - start, 10)
        self.assertIn("no end after 0.5 s", out)


if __name__ == "__main__":
    unittest.main()
