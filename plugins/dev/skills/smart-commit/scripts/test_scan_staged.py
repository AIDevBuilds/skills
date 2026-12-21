#!/usr/bin/env python3
"""Tests for scan_staged.py. Run: python3 test_scan_staged.py

Every "secret" here is a made-up string built at run time; no real credential is used.
"""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan_staged as ss  # noqa: E402

DOT = "."
FAKE_AWS = "AKIA" + "Z" * 16
FAKE_GH = "ghp_" + "x" * 36


def repo_with(files, stage=True):
    d = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-q", d], check=True)
    for path, data in files.items():
        full = os.path.join(d, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as fh:
            fh.write(data if isinstance(data, bytes) else data.encode())
    if stage:
        subprocess.run(["git", "-C", d, "add", "-A"], check=True)
    return d


class ScanTests(unittest.TestCase):
    def test_clean(self):
        d = repo_with({"src/app.py": "print('hi')\n"})
        self.assertEqual(ss.scan(d), [])

    def test_key_pattern_reports_line_not_value(self):
        d = repo_with({"src/conf.py": f"x = 1\nKEY = '{FAKE_AWS}'\n"})
        self.assertEqual(ss.scan(d), [("src/conf.py", "2", "key-pattern")])
        out = io.StringIO()
        with redirect_stdout(out):
            code = ss.main(["--repo", d])
        self.assertEqual(code, 1)
        self.assertNotIn(FAKE_AWS, out.getvalue())

    def test_credential_name_is_not_read(self):
        name = DOT + "env"
        d = repo_with({name: f"TOKEN={FAKE_GH}\n"})
        self.assertEqual(ss.scan(d), [(name, "-", "credential-name")])

    def test_example_file_allowed(self):
        d = repo_with({DOT + "env.example": "TOKEN=\n"})
        self.assertEqual(ss.scan(d), [])

    def test_private_key_by_extension_and_dir(self):
        d = repo_with({"deploy/server.pem": "x\n", "secrets/app.yaml": "a: 1\n"})
        kinds = {(p, k) for p, _, k in ss.scan(d)}
        self.assertIn(("deploy/server.pem", "credential-name"), kinds)
        self.assertIn(("secrets/app.yaml", "credential-name"), kinds)

    def test_generated_and_binary(self):
        d = repo_with({"node_modules/x/index.js": "1\n", "img/logo.png": b"\x89PNG\x00\x01\x02"})
        kinds = {(p, k) for p, _, k in ss.scan(d)}
        self.assertIn(("node_modules/x/index.js", "generated"), kinds)
        self.assertIn(("img/logo.png", "binary"), kinds)

    def test_large_file(self):
        d = repo_with({"data/big.txt": "a" * (2 * 1024 * 1024)})
        self.assertIn(("data/big.txt", "-", "large"), ss.scan(d))

    def test_only_staged_files_are_checked(self):
        d = repo_with({"a.py": "ok = 1\n"})
        with open(os.path.join(d, "b.py"), "w") as fh:
            fh.write(f"t = '{FAKE_GH}'\n")
        self.assertEqual(ss.scan(d), [])

    def test_removed_secret_is_not_flagged(self):
        d = repo_with({"a.py": f"t = '{FAKE_GH}'\n"})
        subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com",
                        "-c", "commit.gpgsign=false", "commit", "-qm", "init"], check=True)
        with open(os.path.join(d, "a.py"), "w") as fh:
            fh.write("t = None\n")
        subprocess.run(["git", "-C", d, "add", "a.py"], check=True)
        self.assertEqual(ss.scan(d), [])

    def test_not_a_repo(self):
        self.assertEqual(ss.main(["--repo", tempfile.mkdtemp()]), 2)


if __name__ == "__main__":
    unittest.main()
