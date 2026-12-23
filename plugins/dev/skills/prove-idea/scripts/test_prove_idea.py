#!/usr/bin/env python3
"""Tests for prove_idea.py and check_model.mjs. Run: python3 test_prove_idea.py (the model tests need node)"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT, CHECK, PAGE = HERE / "prove_idea.py", HERE / "check_model.mjs", HERE.parent / "assets" / "logic.html"


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        base = Path(t.name).resolve()
        self.repo, self.temp = base / "repo", base / "temp"
        self.repo.mkdir(); self.temp.mkdir()
        self.git("init", "-q", "-b", "main")
        (self.repo / "a.py").write_text("A = 1\n")
        (self.repo / ".gitignore").write_text("node_modules/\nlocal.cfg\n")
        (self.repo / "node_modules" / "x").mkdir(parents=True)
        (self.repo / "node_modules" / ".package-lock.json").write_text("{}")
        (self.repo / "local.cfg").write_text("K=1\n")
        self.git("add", "-A"); self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "one")

    def git(self, *a):
        p = subprocess.run(["git", "-C", str(self.repo), *a], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def cli(self, *a, code=0, cwd=None):
        p = subprocess.run([sys.executable, str(SCRIPT), *a], cwd=cwd or self.repo, capture_output=True, text=True,
                           env={**os.environ, "TMPDIR": str(self.temp)})
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def start(self, *more, slug="fast-csv", kind="works", **kw):
        out = self.cli("start", slug, "--kind", kind, "--question", "Fast enough?", "--rule", "yes under 2s", *more, **kw)
        self.copy = next((Path(l.split(None, 1)[1]) for l in out.splitlines() if l.startswith("copy:")), None)
        return out


class Flow(Case):
    def test_start_run_finish_note(self):
        (self.repo / "a.py").write_text("A = 2\n")
        (self.repo / "new.txt").write_text("mine\n")
        self.git("add", "new.txt")
        status = self.git("status", "--porcelain")
        self.assertIn("2 uncommitted file(s)", self.start())
        self.assertEqual((self.copy / "a.py").read_text(), "A = 1\n")
        self.assertFalse((self.copy / "local.cfg").exists())
        (self.copy / "try.py").write_text("print('median=1.3s')\n")
        out = self.cli("run", "fast-csv", "--", "TOKEN=abc123 " + sys.executable + " try.py")
        self.assertIn("median=1.3s", out)
        self.assertIn("[run 1: exit 0", out)
        out = self.cli("finish", "fast-csv", "--answer", "yes", "--because", "1.3s for 10,000 rows", "--not-shown", "real files")
        for text in ("**Answer: Yes.** 1.3s", "**Not shown:** real files", "median=1.3s", "the same files, branch and packages"):
            self.assertIn(text, out)
        self.assertNotIn("abc123", out)
        self.assertFalse(self.copy.exists())
        self.assertEqual(self.git("status", "--porcelain"), status)
        self.assertEqual(self.git("worktree", "list").count("\n"), 1)
        files = self.git("ls-tree", "-r", "--name-only", "idea/fast-csv").split()
        self.assertEqual(sorted(files), [".gitignore", "FINDING.md", "a.py", "try.py"])
        self.assertEqual(self.git("rev-parse", "idea/fast-csv~1"), self.git("rev-parse", "main"))
        self.assertFalse((self.repo / "docs").exists())
        self.assertIn("docs/findings/fast-csv.md", self.cli("note", "fast-csv"))
        self.assertIn("Decided by:** yes under 2s", (self.repo / "docs/findings/fast-csv.md").read_text())
        self.cli("note", "fast-csv", code=2)
        self.assertIn("saved  idea/fast-csv", self.cli("list"))

    def test_with_changes(self):
        (self.repo / "a.py").write_text("A = 2\n")
        self.start("--with-changes")
        self.assertEqual((self.copy / "a.py").read_text(), "A = 2\n")
        self.assertEqual(self.git("status", "--porcelain").strip(), "M a.py")

    def test_packages_are_shared_and_a_change_is_noticed(self):
        self.assertIn("install nothing here", self.start())
        self.assertTrue((self.copy / "node_modules").is_symlink())
        (self.copy / "node_modules" / ".package-lock.json").write_text("{changed}")
        out = self.cli("finish", "fast-csv", "--answer", "unclear", "--because", "x", "--not-shown", "real files")
        self.assertIn("WARNING: the project's own node_modules changed", out)
        self.assertTrue((self.repo / "node_modules" / "x").is_dir())
        self.assertNotIn("node_modules", self.git("ls-tree", "--name-only", "idea/fast-csv"))

    def test_new_packages_get_their_own_folder(self):
        self.start("--new-packages")
        nm = self.copy / "node_modules"
        self.assertFalse(nm.is_symlink())
        nm.mkdir(exist_ok=True)
        (nm / ".package-lock.json").write_text("{more}")
        out = self.cli("finish", "fast-csv", "--answer", "unclear", "--because", "x", "--not-shown", "real files")
        self.assertIn("the same files, branch and packages", out)
        self.assertEqual((self.repo / "node_modules" / ".package-lock.json").read_text(), "{}")

    def test_works_needs_a_run(self):
        self.start()
        self.assertIn("needs at least one run", self.cli("finish", "fast-csv", "--answer", "yes", "--because", "read it", "--not-shown", "real files", code=2))
        self.cli("finish", "fast-csv", "--answer", "unclear", "--because", "no key", "--not-shown", "real files")

    def test_refusals(self):
        self.start()
        self.assertIn("already open", self.start(code=2))
        self.cli("start", "Bad Slug", "--kind", "works", "--question", "q", "--rule", "r", code=2)
        self.cli("run", "nope", "--", "ls", code=2)
        self.assertIn("no answer yet", self.cli("note", "fast-csv", code=2))
        self.cli("finish", "fast-csv", "--answer", "unclear", "--because", "x", "--not-shown", "real files")
        self.assertIn("exists from an earlier idea", self.start(code=2))
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("not a git repository", self.start(code=2, cwd=d))

    def test_works_from_inside_the_copy(self):
        self.start(kind="logic")
        copy = self.copy
        self.assertIn("open   fast-csv", self.cli("list", cwd=copy))
        self.assertIn("hi", self.cli("run", "fast-csv", "--", "echo", "hi", cwd=copy))
        self.cli("run", "fast-csv", "--timeout", "1", "--", "sleep 5", code=124)
        self.cli("run", "fast-csv", "--", "no-such-command", "x", code=127)

    def test_project_hooks_do_not_run(self):
        hook = self.repo / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\ntouch ran\nexit 1\n"); hook.chmod(0o755)
        self.start()
        self.cli("finish", "fast-csv", "--answer", "unclear", "--because", "x", "--not-shown", "real files")
        self.assertFalse((self.repo / "ran").exists())


@unittest.skipUnless(shutil.which("node"), "node not found")
class Model(unittest.TestCase):
    def check(self, *changes, code):
        text = PAGE.read_text()
        for a, b in changes:
            self.assertIn(a, text)
            text = text.replace(a, b, 1)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.html"
            p.write_text(text)
            r = subprocess.run(["node", str(CHECK), str(p)], capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    FIXED = [("s.status === 'cancelled' ? refuse('already cancelled')", "s.status !== 'placed' ? refuse('too late')"),
             ("s.refunded ? refuse('already refunded')", "s.refunded || s.status !== 'cancelled' ? refuse('nothing to refund')")]

    def test_finds_the_surprise_and_the_shortest_way(self):
        out = self.check(code=1)
        self.assertIn("Cancel: went through, expected it to be turned down", out)
        self.assertIn("shortest way: Refund", out)

    def test_a_model_that_holds(self):
        out = self.check(*self.FIXED, code=0)
        self.assertIn("all 4 states", out)
        self.assertIn("holds     a refund only follows", out)

    def test_inputs_endless_states_and_dead_actions(self):
        out = self.check(*self.FIXED, ("initial: { status: 'placed',", "initial: { n: 0, status: 'placed',"),
                         ("  actions: {", "  actions: { add: { label: 'Add', inputs: { by: { try: [1, 7] } }, run: (s, i) => ({ ...s, n: s.n + i.by }) }, "
                          "never: { run: () => refuse('no') },"),
                         ("  rules: [", "  rules: [{ name: 'under 20', holds: (s) => s.n < 20 },"), code=1)
        self.assertIn("the first 5000 states (there are more)", out)
        self.assertIn("shortest way: Add (7) -> Add (7) -> Add (7)", out)
        self.assertIn("never possible: never", out)

    def test_a_model_that_touches_the_page(self):
        self.assertIn("does not run on its own", self.check(("const model = {", "document.title = 'x'; const model = {"), code=2))


if __name__ == "__main__":
    unittest.main()
