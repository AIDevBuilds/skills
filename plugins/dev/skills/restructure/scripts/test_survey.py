"""Tests for survey.py and report.py. Run: python3 test_survey.py"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import report  # noqa: E402
import summary  # noqa: E402
import survey  # noqa: E402


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        for k, v in {"user.name": "t", "user.email": "t@t", "commit.gpgsign": "false"}.items():
            self.git("config", k, v)
        self.write("shop/order_total.py", "def order_total(o):\n    return o\n")
        self.write("shop/order_tax.py", "def order_tax(o):\n    return o\n")
        self.write("shop/audit.py", "def log(x):\n    a = 1\n" + "    a += 1\n" * 20 + "    return a\n")
        self.write("shop/checkout.py", "from shop.order_total import order_total\nfrom shop.order_tax import order_tax\n")
        self.write("shop/invoice.py", "from shop import order_tax\n")
        self.write("tests/test_order_tax.py", "from shop.order_tax import order_tax\n")
        self.commit("start")
        for i in range(4):
            self.write("shop/order_total.py", f"def order_total(o):\n    return o + {i}\n")
            self.write("shop/order_tax.py", f"def order_tax(o):\n    return o + {i}\n")
            self.commit(f"change {i}")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *a):
        subprocess.run(["git", "-C", self.root, *a], check=True, capture_output=True)

    def write(self, path, text):
        p = Path(self.root, path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

    def candidate(self, **kw):
        return {"title": "One order pricing module", "strength": "strong",
                "files": ["shop/order_total.py", "shop/order_tax.py"], "problem": "p", "proposal": "q",
                "gain": "g", "if_deleted": "d", **kw}

    def summary(self, **kw):
        return {"candidate": "One order pricing module", "headline": "Two totals for one order.",
                "problem": "Prices are worked out in two places.", "impact": [{"who": "Customers", "what": "see two totals"}],
                "do_nothing": "It stays.", "options": [{"name": "Do nothing", "gives": "a", "costs": "b"},
                {"name": "One calculation", "gives": "a", "costs": "b", "recommended": True}],
                "risks": [{"risk": "r", "answer": "s"}], "decision": "Agree to a design.", "to_confirm": ["Which is right?"], **kw}

    def render(self, data, *args):
        if data["candidates"]:
            data.setdefault("summary", self.summary())
        j = Path(self.root).parent / f"{os.path.basename(self.root)}.json"
        j.write_text(json.dumps(data))
        self.addCleanup(j.unlink, missing_ok=True)
        return subprocess.run([sys.executable, str(HERE / "report.py"), str(j), *args], cwd=self.root,
                              capture_output=True, text=True)


class Survey(Repo):
    def test_files_that_change_together(self):
        h = survey.hotspots(self.root, 180, None, 15)
        self.assertEqual(h["changed_together"][0]["files"], ["shop/order_tax.py", "shop/order_total.py"])
        self.assertEqual(h["changed_together"][0]["commits_together"], 4)
        self.assertTrue(h["small"])
        self.assertEqual(h["source_files"], 5)
        self.assertNotIn("tests/test_order_tax.py", [r["file"] for r in h["most_changed"]])

    def test_thin_files_leave_out_deep_ones(self):
        thin = [r["file"] for r in survey.hotspots(self.root, 180, None, 15)["thin_files"]]
        self.assertIn("shop/order_tax.py", thin)
        self.assertNotIn("shop/audit.py", thin)

    def test_bulk_commit_is_ignored(self):
        for i in range(45):
            self.write(f"shop/gen{i}.py", "x = 1\n")
        self.commit("bulk")
        self.assertEqual(survey.hotspots(self.root, 180, None, 99)["commits"], 4)

    def test_evidence_counts_importers_and_tests(self):
        ev = survey.evidence(self.root, ["shop/order_total.py", "shop/order_tax.py"], 180)
        self.assertEqual(ev["commits_together"], 4)
        self.assertEqual(sorted(ev["importers"]), ["shop/checkout.py", "shop/invoice.py"])
        self.assertEqual(ev["tests"], ["tests/test_order_tax.py"])

    def test_same_file_name_in_two_folders(self):
        self.write("shop/util.py", "def a():\n    pass\n")
        self.write("mail/util.py", "def b():\n    pass\n")
        self.write("mail/send.py", "from mail.util import b\n")
        self.commit("utils")
        self.assertEqual(survey.evidence(self.root, ["shop/util.py"], 180)["importers"], [])
        self.assertEqual(survey.evidence(self.root, ["mail/util.py"], 180)["importers"], ["mail/send.py"])

    def test_js_imports(self):
        self.write("web/price.ts", "export function price() {}\n")
        self.write("web/cart.ts", "import {\n  price,\n} from './price'\n")
        self.write("web/notes.ts", "// the price is right\nconst price = 1\n")
        self.commit("web")
        self.assertEqual(survey.evidence(self.root, ["web/price.ts"], 180)["importers"], ["web/cart.ts"])

    def test_groups_need_every_link(self):
        linked = {("a", "b"): 5, ("a", "c"): 5, ("b", "c"): 4, ("a", "x"): 3}
        self.assertEqual(survey.groups(linked), [["a", "b", "c"], ["a", "x"]])

    def test_path_scope(self):
        self.write("mail/send.py", "def send():\n    pass\n")
        self.commit("mail")
        h = survey.hotspots(self.root, 180, os.path.join(self.root, "mail"), 15)
        self.assertEqual(h["source_files"], 1)


class Report(Repo):
    def test_writes_both_files_outside_the_repo_with_measured_numbers(self):
        with tempfile.TemporaryDirectory() as out:
            r = self.render({"candidates": [self.candidate(evidence={"commits_together": 999})]}, "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            text = Path(out, "report.md").read_text()
            self.assertIn("(strong)", text)
            self.assertNotIn("999", text)
            self.assertIn("| 4 | 4 | 2 | 2 | 1 |", text)
        st = subprocess.run(["git", "-C", self.root, "status", "--porcelain"], capture_output=True, text=True)
        self.assertEqual(st.stdout, "")

    def test_unbacked_strong_is_lowered(self):
        with tempfile.TemporaryDirectory() as out:
            r = self.render({"candidates": [self.candidate(files=["shop/audit.py"])]}, "--out", out)
            self.assertIn("[worth a look, lowered from strong]", r.stdout)
            self.assertIn("Lowered from strong", Path(out, "report.md").read_text())

    def test_html_is_static_and_escaped(self):
        c = self.candidate(problem="<script>alert(1)</script>",
                           before={"edges": [["checkout", "shop/order_tax.py"], ["checkout", "<b>x</b>"]]},
                           after={"edges": [["checkout", "pricing"]]})
        with tempfile.TemporaryDirectory() as out:
            self.render({"candidates": [c]}, "--out", out)
            page = Path(out, "report.html").read_text()
        self.assertNotIn("<script", page)
        self.assertNotIn("<b>x", page)
        self.assertNotRegex(page, r"(src|href)=")
        self.assertEqual(page.count("<svg"), 2)

    def test_refuses_to_write_inside_the_repo(self):
        r = self.render({"candidates": []}, "--out", os.path.join(self.root, "docs"))
        self.assertNotEqual(r.returncode, 0)

    def test_missing_field_is_named(self):
        r = self.render({"candidates": [self.candidate(if_deleted="")]})
        self.assertIn("if_deleted", r.stderr)

    def test_summary_comes_first_with_measured_size_and_no_estimate(self):
        with tempfile.TemporaryDirectory() as out:
            r = self.render({"candidates": [self.candidate()]}, "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            text, page = Path(out, "report.md").read_text(), Path(out, "report.html").read_text()
        self.assertLess(text.index("Summary for decision makers"), text.index("For developers"))
        self.assertLess(page.index("Summary for decision makers"), page.index("For developers"))
        top = text[:text.index("For developers")]
        self.assertIn("code files to reshape: 2; places in the code that use it: 2; changes made to it: 4", top)
        self.assertIn("Not estimated", top)
        self.assertNotIn(".py", top)

    def test_summary_rules(self):
        for bad, said in (({"headline": "order_tax.py is wrong"}, "names code"), ({"problem": "see add_tax()"}, "names code"),
                          ({"decision": "Approve two weeks of work"}, "estimates time"), ({"to_confirm": []}, "to_confirm"),
                          ({"candidate": "Another"}, "title of one"),
                          ({"options": [{"name": "One calculation", "gives": "a", "costs": "b", "recommended": True}]}, "Do nothing")):
            with self.subTest(bad=bad):
                r = self.render({"candidates": [self.candidate()], "summary": self.summary(**bad)})
                self.assertNotEqual(r.returncode, 0)
                self.assertIn(said, r.stderr)

    def test_history_in_the_problem_is_not_an_estimate(self):
        ok = self.summary(problem="Changed 10 times in the last 6 months; 71.28 against 65.45.")
        self.assertIs(summary.check(ok, [ok["candidate"]]), ok)

    def test_cycle_does_not_hang(self):
        self.assertEqual(set(report.ranks(["a", "b"], [["a", "b"], ["b", "a"]])), {"a", "b"})


if __name__ == "__main__":
    unittest.main()
