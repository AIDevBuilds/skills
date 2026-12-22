"""Tests for explain.py and trace.py. Run: python3 test_explain.py"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = "import os\n\n\ndef helper(x):\n    return x\n\n\ndef handle(x):\n    reread = helper(x)\n    return reread\n"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(os.path.realpath(tmp.name))
        self.temp, self.repo = root / "temp", root / "repo"
        self.temp.mkdir()
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        for k, v in {"user.name": "t", "user.email": "t@t", "commit.gpgsign": "false"}.items():
            self.git("config", k, v)
        self.write("app/main.py", APP)
        self.write("test_app.py", "import unittest\nfrom app.main import handle\n\n\nclass T(unittest.TestCase):\n"
                                  "    def test_it(self):\n        self.assertEqual(handle(2), 2)\n")
        self.commit()

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.repo), *a], check=True, capture_output=True, text=True).stdout

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")

    def write(self, name, text):
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def run_it(self, script, *a, cwd=None):
        return subprocess.run([sys.executable, str(HERE / script), *a], cwd=cwd or self.repo, capture_output=True,
                              text=True, env={**os.environ, "TMPDIR": str(self.temp)})

    def data(self, **over):
        d = {"title": "How <it> works", "answer": "It calls `helper`.",
             "steps": [{"from": "Client", "to": "App", "does": "Calls it", "at": "app/main.py:8", "symbol": "handle"},
                       {"from": "App", "to": "App", "does": "Helps", "at": "app/main.py:4", "symbol": "helper"}], **over}
        p = self.temp / "e.json"
        p.write_text(json.dumps(d))
        return str(p)


class Check(Base):
    def test_right(self):
        r = self.run_it("explain.py", "check", "app/main.py:8=handle", "app/main.py:1=import os")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "2 of 2 references are right"))

    def test_from_a_subfolder_paths_are_from_the_root(self):
        self.assertEqual(self.run_it("explain.py", "check", "app/main.py:8=handle", cwd=self.repo / "app").returncode, 0)

    def test_moved_goes_to_the_definition(self):
        r = self.run_it("explain.py", "check", "app/main.py:6=helper")
        self.assertEqual(r.returncode, 1)
        self.assertIn("app/main.py:4", r.stdout)

    def test_part_of_a_word_does_not_count(self):
        self.assertIn("nowhere in the file", self.run_it("explain.py", "check", "app/main.py:9=read").stdout)

    def test_ambiguous_lists_the_lines(self):
        self.assertIn("on lines 4, 5, 8, 9", self.run_it("explain.py", "check", "app/main.py:1=x").stdout)

    def test_missing_file_past_the_end_and_outside(self):
        r = self.run_it("explain.py", "check", "no.py:1=x", "../../etc/hosts:1=localhost", "app/main.py:99=nope", "app/main.py=x")
        self.assertEqual(r.stdout.count("WRONG"), 4)
        self.assertIn("outside the repository", r.stdout)


class Render(Base):
    def test_markdown_and_page_with_no_write_in_the_repo(self):
        r = self.run_it("explain.py", "render", self.data(), "--html")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("**Client → App:** Calls it (`handle`, `app/main.py:8`)", r.stdout)
        self.assertEqual(self.git("status", "--porcelain"), "")
        page = Path(re.search(r"html: (.+)", r.stdout).group(1)).read_text(encoding="utf-8")
        self.assertIn("How &lt;it&gt; works", page)
        self.assertIn("<code>helper</code>", page)
        self.assertNotIn("<script", page)
        self.assertEqual(page.count('class="num"'), 2)

    def test_moved_is_corrected_and_wrong_is_refused(self):
        steps = json.loads(Path(self.data()).read_text())["steps"]
        steps[1]["at"] = "app/main.py:2"
        self.assertIn("corrected: app/main.py:2 -> app/main.py:4",
                      self.run_it("explain.py", "render", self.data(steps=steps)).stdout)
        bad = self.data(gotchas=[{"text": "t", "at": "app/main.py:1", "symbol": "gone"}])
        self.assertEqual(self.run_it("explain.py", "render", bad, "--save", "it").returncode, 1)
        self.assertFalse((self.repo / "docs").exists())

    def test_missing_fields_and_too_many_parts(self):
        self.assertIn("missing: answer", self.run_it("explain.py", "render", self.data(answer="")).stderr)
        step = {"from": "a", "to": "b", "does": "c", "at": "app/main.py:8", "symbol": "handle"}
        self.assertIn("step 1 is missing: to", self.run_it("explain.py", "render", self.data(steps=[{**step, "to": ""}])).stderr)
        many = [{**step, "from": f"p{i}", "to": f"p{i + 1}"} for i in range(9)]
        self.assertIn("at most 8", self.run_it("explain.py", "render", self.data(steps=many)).stderr)

    def test_save_stamps_refuses_overwrite_and_goes_stale(self):
        page = "docs/explanations/it.md"
        self.assertEqual(self.run_it("explain.py", "render", self.data(), "--save", "it").returncode, 0)
        self.assertIn("--replace", self.run_it("explain.py", "render", self.data(), "--save", "it").stderr)
        self.assertEqual(self.run_it("explain.py", "render", self.data(), "--save", "it", "--replace").returncode, 0)
        self.commit()
        self.assertIn("CURRENT", self.run_it("explain.py", "stale", page).stdout)
        self.write("app/main.py", APP + "\n# more\n")
        for where, name in ((self.repo, page), (self.repo / "docs", "explanations/it.md")):
            r = self.run_it("explain.py", "stale", name, cwd=where)
            self.assertEqual(r.returncode, 1)
            self.assertIn("STALE: 1 of 1", r.stdout)
        self.assertIn("uncommitted changes", self.run_it("explain.py", "render", self.data()).stdout)

    def test_bad_slug(self):
        self.assertEqual(self.run_it("explain.py", "render", self.data(), "--save", "../x").returncode, 1)


class Trace(Base):
    def test_python_in_order_and_marks_steps(self):
        r = self.run_it("trace.py", "--", sys.executable, "-m", "unittest", "test_app")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("frozen", r.stdout)
        self.assertLess(r.stdout.index("main.py:8 handle"), r.stdout.index("main.py:4 helper"))
        self.assertEqual(self.git("status", "--porcelain", "--ignored"), "")
        found = re.search(r"trace: (.+)", r.stdout).group(1)
        out = self.run_it("explain.py", "render", self.data(), "--trace", found).stdout
        self.assertEqual(out.count("Seen running."), 2)

    def test_failing_command_is_reported(self):
        r = self.run_it("trace.py", "--", sys.executable, "-c",
                        "import sys; sys.path.insert(0, '.'); from app.main import handle; handle(1); raise SystemExit(3)")
        self.assertEqual(r.returncode, 1)
        self.assertIn("exit 3", r.stdout)

    def test_nothing_seen_missing_command_and_timeout(self):
        self.assertIn("no function", self.run_it("trace.py", "--", "true").stdout)
        self.assertIn("command not found", self.run_it("trace.py", "--", "no-such-cmd").stderr)
        self.assertIn("stopped after 1 s", self.run_it("trace.py", "--timeout", "1", "--", "sleep", "5").stderr)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_node(self):
        self.write("lib.js", "const inner = (x) => x + 1;\nfunction outer(x) { return inner(x); }\n"
                             "function unused() {}\nmodule.exports = { outer, unused };\n")
        self.write("lib.test.js", "require('node:test')('t', () => { require('./lib').outer(1); });\n")
        r = self.run_it("trace.py", "--", "node", "--test", "lib.test.js")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("lib.js outer x1", r.stdout)
        self.assertIn("lib.js inner x1", r.stdout)
        self.assertNotIn("unused", r.stdout)


if __name__ == "__main__":
    unittest.main()
