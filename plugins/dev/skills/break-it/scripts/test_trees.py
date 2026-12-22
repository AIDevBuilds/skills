"""Tests for trees.py. Run: python3 test_trees.py"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "trees.py"


def sh(cwd, *args, check=True):
    return subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, check=check).stdout


class TreesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = tempfile.TemporaryDirectory()
        self.env = {**os.environ, "TMPDIR": self.state.name}
        r = self.repo = os.path.realpath(self.tmp.name)
        sh(r, "git", "init", "-q", "-b", "main")
        for k, v in {"user.name": "t", "user.email": "t@t", "commit.gpgsign": "false"}.items():
            sh(r, "git", "config", k, v)
        Path(r, "calc.py").write_text("def half(n):\n    return n / 2\n")
        Path(r, ".gitignore").write_text("node_modules/\n")
        sh(r, "git", "add", "-A")
        sh(r, "git", "commit", "-qm", "base")
        sh(r, "git", "checkout", "-qb", "feature")
        # the change under test: one edit to a tracked file, one new untracked file
        Path(r, "calc.py").write_text("def half(n):\n    return n // 2\n")
        Path(r, "parse.py").write_text("def first(s):\n    return s.split(',')[0][0]\n")
        os.makedirs(os.path.join(r, "node_modules", "dep"))

    def tearDown(self):
        self.run_script("remove", check=False)
        self.tmp.cleanup()
        self.state.cleanup()

    def run_script(self, *args, check=True):
        out = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo, env=self.env,
                             capture_output=True, text=True)
        if check and out.returncode != 0:
            raise AssertionError(out.stderr + out.stdout)
        return out

    def user_state(self):
        return (sh(self.repo, "git", "status", "--porcelain"), sh(self.repo, "git", "diff"),
                sh(self.repo, "git", "diff", "--cached"))

    def test_plan_counts_untracked_and_picks_one_lens_for_small_change(self):
        plan = json.loads(self.run_script("plan", "--base", "main").stdout)
        self.assertIn("parse.py", plan["files"])
        self.assertIn("calc.py", plan["files"])
        self.assertEqual(plan["lenses"], ["inputs"])
        self.assertFalse(plan["security_sensitive"])

    def test_plan_adds_security_lens(self):
        Path(self.repo, "db.py").write_text("def get(c, id):\n    return c.execute(f'select {id}')\n")
        plan = json.loads(self.run_script("plan", "--base", "main").stdout)
        self.assertIn("security", plan["lenses"])

    def test_create_snapshots_change_without_touching_user_state(self):
        before = self.user_state()
        made = json.loads(self.run_script("create", "--lenses", "inputs,callers", "--base", "main").stdout)
        self.assertEqual(self.user_state(), before)
        for path in made["trees"].values():
            self.assertIn("n // 2", Path(path, "calc.py").read_text())
            self.assertTrue(Path(path, "parse.py").exists())
            self.assertTrue(os.path.islink(os.path.join(path, "node_modules")))
            self.assertTrue(path.startswith(os.path.realpath(self.state.name)))

    def test_run_at_change_and_base_and_keep_evidence(self):
        made = json.loads(self.run_script("create", "--lenses", "inputs", "--base", "main").stdout)
        tree = made["trees"]["inputs"]
        Path(tree, "repro_half.py").write_text("from calc import half\nassert half(3) == 1.5, half(3)\n")
        at_change = self.run_script("run", "--from", tree, "--files", "repro_half.py", "--name",
                                    "01-half", "--", "python3 repro_half.py").stdout
        self.assertIn("exit: 1", at_change)
        self.assertIn("AssertionError: 1", at_change)
        at_base = self.run_script("run", "--from", tree, "--files", "repro_half.py", "--at", "base",
                                  "--name", "01-half", "--", "python3 repro_half.py").stdout
        self.assertIn("exit: 0", at_base)
        ev = Path(at_change.split("evidence: ")[1].strip())
        self.assertTrue((ev / "repro_half.py").exists())
        self.assertIn("exit: 1", (ev / "output-change.txt").read_text())
        self.assertIn("exit: 0", (ev / "output-base.txt").read_text())
        # the fresh verify trees are gone; only the adversary tree is listed
        listed = sh(self.repo, "git", "worktree", "list")
        self.assertNotIn("verify-", listed)

    def test_run_timeout(self):
        made = json.loads(self.run_script("create", "--lenses", "inputs", "--base", "main").stdout)
        out = self.run_script("run", "--from", made["trees"]["inputs"], "--timeout", "1", "--",
                              "sleep 5").stdout
        self.assertIn("exit: timeout", out)

    def test_remove_leaves_only_the_users_tree(self):
        before = self.user_state()
        self.run_script("create", "--lenses", "inputs,failures", "--base", "main")
        self.run_script("remove")
        listed = sh(self.repo, "git", "worktree", "list").strip().splitlines()
        self.assertEqual(len(listed), 1)
        self.assertEqual(self.user_state(), before)
        self.assertTrue(Path(self.repo, "node_modules", "dep").is_dir())

    def test_unknown_lens(self):
        out = self.run_script("create", "--lenses", "style", check=False)
        self.assertNotEqual(out.returncode, 0)

    def test_drop_tree_refuses_outside_paths(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import trees
        with self.assertRaises(SystemExit):
            trees.drop_tree(self.repo, Path(self.repo), Path(self.state.name))
        self.assertTrue(Path(self.repo, "calc.py").exists())


if __name__ == "__main__":
    unittest.main()
