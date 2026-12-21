#!/usr/bin/env python3
"""Tests for count_callers.py. Run: python3 test_count_callers.py"""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import count_callers as cc  # noqa: E402


def make_repo(files, git=True):
    d = tempfile.mkdtemp()
    for path, text in files.items():
        full = os.path.join(d, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as fh:
            fh.write(text)
    if git:
        subprocess.run(["git", "init", "-q", d], check=True)
        subprocess.run(["git", "-C", d, "add", "-A"], check=True)
    return d


class CountTests(unittest.TestCase):
    def test_python_def_import_and_calls(self):
        d = make_repo({
            "app/fees.py": "def apply_fee(x):\n    return x\n",
            "app/orders.py": "from app.fees import apply_fee\n\ntotal = apply_fee(1) + apply_fee(2)\n",
            "app/cart.py": "y = apply_fee(3)\n",
            "tests/test_fees.py": "from app.fees import apply_fee\nassert apply_fee(1) == 1\n",
        })
        r = cc.count(d, "apply_fee")
        self.assertEqual(r["definitions"], 1)
        self.assertEqual(r["call_sites"], 3)  # one line in orders, cart, test
        self.assertEqual(r["files"], 3)
        self.assertEqual(r["test_refs"], 1)

    def test_js_const_and_spec_file(self):
        d = make_repo({
            "src/util.js": "export const formatPrice = (n) => n;\n",
            "src/a.js": "import { formatPrice } from './util';\nformatPrice(1);\n",
            "src/a.spec.js": "expect(formatPrice(1)).toBe(1);\n",
        })
        r = cc.count(d, "formatPrice")
        self.assertEqual((r["definitions"], r["call_sites"], r["test_refs"]), (1, 2, 1))

    def test_export_lists_are_not_call_sites(self):
        d = make_repo({
            "src/orders.js": "async function fetchOrders() {}\nfetchOrders();\nmodule.exports = { fetchOrders };\n",
            "src/b.js": "exports.fetchOrders = fetchOrders;\n",
            "pkg/__init__.py": "__all__ = ['fetchOrders']\n",
        })
        r = cc.count(d, "fetchOrders")
        self.assertEqual((r["definitions"], r["call_sites"]), (1, 1))

    def test_whole_words_only(self):
        d = make_repo({"a.py": "def load():\n    pass\nload()\nreload()\nload_all()\n"})
        self.assertEqual(cc.count(d, "load")["call_sites"], 1)

    def test_comparison_is_not_definition(self):
        d = make_repo({"a.py": "limit = 5\nif limit == 3:\n    pass\n"})
        r = cc.count(d, "limit")
        self.assertEqual((r["definitions"], r["call_sites"]), (1, 1))

    def test_walk_without_git_skips_node_modules(self):
        d = make_repo({"a.js": "run();\n", "node_modules/x/b.js": "run();\n"}, git=False)
        self.assertEqual(cc.count(d, "run")["call_sites"], 1)

    def test_untracked_files_ignored_in_git(self):
        d = make_repo({"a.py": "go()\n"})
        with open(os.path.join(d, "scratch.py"), "w") as fh:
            fh.write("go()\n")
        self.assertEqual(cc.count(d, "go")["call_sites"], 1)

    def test_rejects_bad_symbol(self):
        d = make_repo({"a.py": "x = 1\n"})
        self.assertEqual(cc.main(["--root", d, "rm -rf"]), 2)

    def test_dotted_symbol_uses_last_part(self):
        d = make_repo({"a.py": "obj.save()\nsave()\n"})
        self.assertEqual(cc.count(d, "save")["call_sites"], 2)
        self.assertEqual(cc.main(["--root", d, "Order.save"]), 0)


if __name__ == "__main__":
    unittest.main()
