#!/usr/bin/env python3
"""Tests for prune_comments.py. Run: python3 test_prune_comments.py"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prune_comments as pc  # noqa: E402


def found(text, kind, path="x"):
    return [t for w, t, _ in pc.split(text, kind, path.endswith("tsx")) if w == "com"]


class Reading(unittest.TestCase):
    def test_every_character_is_kept(self):
        text = "a = `x ${b /* c */ + `n ${d}` } // no`; // yes\n'don\\'t // no'; /re[/]\\/ '/.test(q) // two\n"
        self.assertEqual("".join(t for _, t, _ in pc.split(text, "js")), text)
        self.assertEqual(found(text, "js"), ["/* c */", "// yes", "// two"])

    def test_not_comments(self):
        for kind, text in (("js", "u = 'http://x'; v = a / b / c;\n"), ("js", "<p>see http://x.y and don't</p>\n"), ("go", "s := `a // b`\n"),
                           ("hash", "echo $# ${a#b} \"# no\" x#y\ncat <<EOF\n# text\nEOF\n"), ("yaml", "a: b#c\nd: '# no'\n"),
                           ("sql", "select '-- no'\n"), ("css", "a { background: url(http://x) }\n"), ("rust", "let u = \"// no\";\n"),
                           ("c", "char *s = \"/* no */\";\n")):
            self.assertEqual(found(text, kind), [], (kind, text))

    def test_comments(self):
        for kind, text, want in (("hash", "a=1 # one\n", ["# one"]), ("sql", "a -- one\n/* two */", ["-- one", "/* two */"]),
                                 ("rust", "/* a /* b */ c */ fn x<'a>() {} // d", ["/* a /* b */ c */", "// d"]), ("html", "<b><!-- x\ny --></b>", ["<!-- x\ny -->"]),
                                 ("ruby", "a\n=begin\nx\n=end\nb # c", ["=begin\nx\n=end", "# c"]), ("yaml", "a: 1  # one\n", ["# one"])):
            self.assertEqual([c.strip() for c in found(text, kind)], want, (kind, text))

    def test_jsx_comment_is_one_piece(self):
        self.assertEqual(found("<a>\n  {/* gone */}\n  <b/>\n</a>\n", "js", "a.tsx"), ["{/* gone */}"])
        self.assertEqual(found("const f = () => {/* noop */}\n", "js", "a.tsx"), ["/* noop */"])

    def test_tool_comments(self):
        for t in ("// eslint-disable-next-line no-console", "// @ts-expect-error", "x = 1  # noqa: E501", "# type: ignore[arg-type]", "//go:build linux",
                  "// SPDX-License-Identifier: MIT", "/* istanbul ignore next */", "#!/bin/sh", "# shellcheck disable=SC2086", "/* webpackChunkName: 'a' */",
                  "/* @__PURE__ */", "// Output: 3", "# pragma: no cover", "//nolint:errcheck", "// SAFETY: checked above", "# frozen_string_literal: true"):
            self.assertTrue(pc.is_tool(t, 1, [t]), t)
        self.assertTrue(pc.is_tool("# v4", 1, ["  uses: a/b@" + "0" * 40 + " # v4"]))
        for t in ("// add one", "# type of the row", "// the output is sorted", "// go back"):
            self.assertFalse(pc.is_tool(t, 1, [t]), t)

    def test_switched_off_code(self):
        for t in ("// const a = load();", "# self.save()", "// if (x) {\n//   run();\n// }"):
            self.assertTrue(pc.looks_like_code(t), t)
        for t in ("// load the rows first", "# Keep in step with schema.sql", "// returns null when closed"):
            self.assertFalse(pc.looks_like_code(t), t)


class Repo(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        base = Path(t.name).resolve()
        self.repo, self.temp = base / "r", base / "t"
        self.repo.mkdir(); self.temp.mkdir()
        self.git("init", "-q", "-b", "main")
        self.put("a.js", "// Sends at most retryCount times.\nexport function send(retryCount) {\n  return retryCount;\n}\n\n\n\n\n\n\n\n// far away\nexport const z = 1;\n")
        self.put("b.py", 'def f():\n    """Say f."""\n    return 1  # noqa\n')
        self.commit("one")
        self.git("checkout", "-q", "-b", "work")

    def put(self, name, text):
        (self.repo / name).write_text(text)

    def git(self, *a):
        p = subprocess.run(["git", "-C", str(self.repo), *a], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def commit(self, m):
        self.git("add", "-A"); self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", m)

    def cli(self, *a, code=0):
        p = subprocess.run([sys.executable, str(HERE / "prune_comments.py"), *a], cwd=self.repo, capture_output=True, text=True,
                           env={**os.environ, "TMPDIR": str(self.temp)})
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def snap(self, *a):
        self.out = self.cli("list", *a)
        return re.search(r"snapshot: (\w+)", self.out)[1]

    def change(self):
        self.put("a.js", "// Sends at most retryCount times.\nexport function send(limit) {\n  // return the limit\n  return limit; // eslint-disable-line\n}\n"
                         "\n\n\n\n\n\n\n// far away\nexport const z = 1;\n")

    def test_scope_is_the_change(self):
        self.change(); self.commit("two")
        self.put("new.ts", "// brand new\nlet a = 1;\n")
        self.snap()
        for text in ("changes since main", "1       older, names retryCount, which the change removed", "3       new // return the limit", "above: return limit",
                     "4       new [TOOL]", "new.ts\n  1       new // brand new"):
            self.assertIn(text, self.out)
        self.assertNotIn("far away", self.out)
        self.assertNotIn("b.py", self.out)
        self.assertIn("4 comment(s), 2 added by the change", self.out)  # not the older one, not the one a tool reads

    def test_named_files_give_everything(self):
        self.snap("a.js", "b.py")
        self.assertIn("far away", self.out)
        self.assertIn('[doc] """Say f."""', self.out)
        self.assertIn("[TOOL] # noqa", self.out)

    def test_nothing_to_do(self):
        self.assertIn("nothing in scope", self.cli("list"))

    def test_only_comments_changed(self):
        self.change()
        i = self.snap()
        self.put("a.js", (self.repo / "a.js").read_text().replace("  // return the limit\n", "").replace("retryCount times", "limit times"))
        out = self.cli("check", i)
        self.assertIn("proven", out)
        self.assertIn("2 comment(s) removed or reworded, 1 new", out)

    def test_code_changed(self):
        self.change()
        i = self.snap()
        self.put("a.js", (self.repo / "a.js").read_text().replace("return limit;", "return limit + 1;"))
        out = self.cli("check", i, code=1)
        self.assertIn("a.js: code changed, was: 'return limit ;', is: 'return limit + 1 ;'", out)
        self.assertIn("not proven", out)

    def test_tool_comment_lost_and_file_out_of_scope(self):
        self.change()
        i = self.snap()
        self.put("a.js", (self.repo / "a.js").read_text().replace(" // eslint-disable-line", ""))
        self.put("b.py", "x = 1\n")
        out = self.cli("check", i, code=1)
        self.assertIn("a comment that a tool reads is gone or changed: '// eslint-disable-line'", out)
        self.assertIn("b.py: edited, but it was not in scope", out)

    def test_python(self):
        i = self.snap("b.py")
        self.put("b.py", "def f():\n    return 1  # noqa\n")
        self.assertIn("proven", self.cli("check", i))
        self.put("b.py", 'def f():\n    """Say f."""\n    return 2  # noqa\n')
        self.assertIn("code changed", self.cli("check", i, code=1))
        self.put("b.py", 'def f():\n')
        self.assertIn("no longer parses", self.cli("check", i, code=1))

    def test_bad_id_and_outside(self):
        self.assertIn("no snapshot", self.cli("check", "zz", code=2))
        self.assertIn("not in this repository", self.cli("list", "/etc/hosts", code=2))


if __name__ == "__main__":
    unittest.main()
