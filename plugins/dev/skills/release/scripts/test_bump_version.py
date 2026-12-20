#!/usr/bin/env python3
"""Tests for bump_version.py. Run: python3 test_bump_version.py"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bump_version as bv  # noqa: E402

MARKET = """{
  "name": "shop",
  "plugins": [
    {
      "name": "dev",
      "source": "./plugins/dev",
      "version": "0.3.1"
    },
    {
      "name": "other",
      "source": "./plugins/other",
      "version": "1.0.0"
    }
  ]
}
"""


class BumpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = bv.main([*args[:1], *args[1:], "--root", str(self.root)])
        return code, out.getvalue(), err.getvalue()

    def test_next_version(self):
        self.assertEqual(bv.next_version("1.2.3", "patch"), "1.2.4")
        self.assertEqual(bv.next_version("1.2.3", "minor"), "1.3.0")
        self.assertEqual(bv.next_version("1.2.3", "major"), "2.0.0")
        self.assertEqual(bv.next_version("1.2.3", "1.5.0"), "1.5.0")
        with self.assertRaises(bv.Refused):
            bv.next_version("1.2.3", "huge")

    def test_pyproject_only_dry_run_changes_nothing(self):
        p = self.write("pyproject.toml", '[project]\nname = "x"\nversion = "0.4.2"\n\n[tool.ruff]\nversion = "9"\n')
        code, out, _ = self.run_cli("bump", "minor")
        self.assertEqual(code, 0)
        self.assertIn('+version = "0.5.0"', out)
        self.assertIn("dry run", out)
        self.assertIn('version = "0.4.2"', p.read_text())

    def test_write_keeps_layout_and_other_keys(self):
        p = self.write("package.json", '{\n  "name": "x",\n  "version": "1.0.0",\n  "dependencies": {\n    "a": {"version": "9.9.9"}\n  }\n}\n')
        code, out, _ = self.run_cli("bump", "patch", "--write")
        self.assertEqual(code, 0, out)
        text = p.read_text()
        self.assertIn('"version": "1.0.1"', text)
        self.assertIn('"version": "9.9.9"', text)
        self.assertTrue(text.startswith('{\n  "name": "x",'))

    def test_disagreeing_fields_refuse(self):
        self.write("package.json", '{"version": "1.0.0"}')
        self.write("VERSION", "1.0.1\n")
        code, _, err = self.run_cli("bump", "patch", "--write")
        self.assertEqual(code, 1)
        self.assertIn("disagree", err)
        self.assertIn('"1.0.0"', (self.root / "package.json").read_text())

    def test_plugin_mode_touches_only_that_plugin(self):
        self.write(".claude-plugin/marketplace.json", MARKET)
        pj = self.write("plugins/dev/.claude-plugin/plugin.json", '{\n  "name": "dev",\n  "version": "0.3.1"\n}\n')
        code, out, _ = self.run_cli("bump", "minor", "--plugin", "dev", "--write")
        self.assertEqual(code, 0, out)
        market = json.loads((self.root / ".claude-plugin/marketplace.json").read_text())
        self.assertEqual([p["version"] for p in market["plugins"]], ["0.4.0", "1.0.0"])
        self.assertIn('"version": "0.4.0"', pj.read_text())

    def test_dynamic_pyproject_version_refuses(self):
        self.write("pyproject.toml", '[project]\nname = "x"\ndynamic = ["version"]\n')
        code, _, err = self.run_cli("bump", "patch")
        self.assertEqual(code, 1)
        self.assertIn("dynamic", err)

    def test_not_above_current_refuses(self):
        self.write("VERSION", "2.0.0\n")
        code, _, err = self.run_cli("bump", "1.9.0")
        self.assertEqual(code, 1)
        self.assertIn("not above", err)

    def test_nothing_found_refuses(self):
        code, _, err = self.run_cli("detect")
        self.assertEqual(code, 1)
        self.assertIn("no version field", err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
