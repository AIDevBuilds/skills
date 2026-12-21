"""Tests for order_graph.py. Run: python3 -m unittest test_order_graph.py (from this folder)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import order_graph as og  # noqa: E402

BRIEF = """---
id: report-export
---
## Acceptance tests
- **AT1** (`GET /reports/:id.csv`): Given a sales report, when exported, then a CSV downloads.
- **AT2** (`GET /reports/:id.csv`): Given an empty report, when exported, then headers only.
- **AT3** (`GET /reports`): Given a report list, when shown, then each has an Export link.
"""


def order(oid, title, deps="", files="src/a.py", acc="", kind="feature", status="todo", verify="pytest"):
    return (f"---\nid: {oid}\ntitle: {title}\nkind: {kind}\nstatus: {status}  # todo | doing | done\n"
            f"depends_on: [{deps}]\nfiles: [{files}]\nacceptance: [{acc}]\nverify: {verify}\n---\n\n# {title}\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "report-export"
        self.dir.mkdir()
        self.brief = Path(self.tmp.name) / "brief.md"
        self.brief.write_text(BRIEF)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        (self.dir / name).write_text(text)

    def run_check(self, brief=True):
        orders, errors = og.load(self.dir)
        more, warnings = og.check(orders, og.brief_tests(self.brief) if brief else None)
        return orders, errors + more, warnings


class ParseTests(Base):
    def test_front_matter(self):
        meta = og.parse_front_matter(order("1", "X", deps="01, '02'", files="src/**, tests/x.py"))
        self.assertEqual(meta["depends_on"], ["01", "02"])
        self.assertEqual(meta["files"], ["src/**", "tests/x.py"])
        self.assertEqual(meta["status"], "todo")

    def test_ids_are_normalised(self):
        self.assertEqual(og.norm_id("1"), "01")
        self.assertEqual(og.norm_id("#3"), "03")

    def test_unclosed_front_matter_is_an_error(self):
        self.write("01-x.md", "---\nid: 1\n")
        _, errors, _ = self.run_check(brief=False)
        self.assertTrue(any("no front matter" in e for e in errors))

    def test_index_and_other_files_ignored(self):
        self.write("index.md", "# index")
        self.write("notes.md", "x")
        self.write("01-a.md", order("01", "A", acc="AT1, AT2, AT3"))
        orders, errors, _ = self.run_check()
        self.assertEqual(list(orders), ["01"])
        self.assertEqual(errors, [])


class CheckTests(Base):
    def test_clean_plan(self):
        self.write("01-a.md", order("01", "Export one report", files="src/export/**", acc="AT1, AT2"))
        self.write("02-b.md", order("02", "Export link", deps="01", files="src/export/**, src/ui/list.py", acc="AT3"))
        _, errors, warnings = self.run_check()
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_uncovered_acceptance_test(self):
        self.write("01-a.md", order("01", "A", acc="AT1, AT2"))
        _, errors, _ = self.run_check()
        self.assertIn("AT3 is covered by no work order", errors)

    def test_unknown_acceptance_id(self):
        self.write("01-a.md", order("01", "A", acc="AT1, AT2, AT3, AT9"))
        _, errors, _ = self.run_check()
        self.assertTrue(any("AT9" in e for e in errors))

    def test_test_claimed_twice_is_a_warning(self):
        self.write("01-a.md", order("01", "A", files="a.py", acc="AT1, AT2, AT3"))
        self.write("02-b.md", order("02", "B", deps="01", files="b.py", acc="AT1"))
        _, errors, warnings = self.run_check()
        self.assertEqual(errors, [])
        self.assertTrue(any("AT1 is claimed by 01, 02" in w for w in warnings))

    def test_missing_dependency(self):
        self.write("01-a.md", order("01", "A", deps="07", acc="AT1, AT2, AT3"))
        _, errors, _ = self.run_check()
        self.assertIn("01 depends on 07, which does not exist", errors)

    def test_cycle(self):
        self.write("01-a.md", order("01", "A", deps="02", files="a.py", acc="AT1"))
        self.write("02-b.md", order("02", "B", deps="01", files="b.py", acc="AT2, AT3"))
        _, errors, _ = self.run_check()
        self.assertTrue(any(e.startswith("circular dependency") for e in errors))

    def test_duplicate_id(self):
        self.write("01-a.md", order("01", "A", acc="AT1, AT2, AT3"))
        self.write("02-b.md", order("01", "B"))
        _, errors, _ = self.run_check()
        self.assertTrue(any("also used by" in e for e in errors))

    def test_no_files_or_verify(self):
        self.write("01-a.md", order("01", "A", files="", verify="", acc="AT1, AT2, AT3"))
        _, errors, _ = self.run_check()
        self.assertIn("01 lists no files", errors)
        self.assertIn("01 has no verify command", errors)

    def test_shared_files_without_order(self):
        self.write("01-a.md", order("01", "CSV", files="src/export/format.ts", acc="AT1, AT2"))
        self.write("02-b.md", order("02", "Link", files="src/export/format.ts, src/ui.ts", acc="AT3"))
        _, _, warnings = self.run_check()
        self.assertTrue(any("01 and 02 both touch src/export/format.ts" in w for w in warnings))

    def test_shared_files_with_order_is_fine(self):
        self.write("01-a.md", order("01", "CSV", files="src/export/**", acc="AT1, AT2"))
        self.write("02-b.md", order("02", "Link", deps="01", files="src/export/format.ts", acc="AT3"))
        _, _, warnings = self.run_check()
        self.assertEqual(warnings, [])

    def test_feature_without_acceptance_warns_structural_does_not(self):
        self.write("01-a.md", order("01", "Prefactor", kind="prefactor", files="a.py"))
        self.write("02-b.md", order("02", "Thing", deps="01", files="b.py"))
        self.write("03-c.md", order("03", "All", deps="02", files="c.py", acc="AT1, AT2, AT3"))
        _, _, warnings = self.run_check()
        self.assertEqual(warnings, ["02 is a feature work order with no acceptance test"])


class GlobTests(unittest.TestCase):
    def test_overlap(self):
        cases = [("src/a.py", "src/a.py", True), ("src/**", "src/x/y.py", True),
                 ("src/a*.py", "src/b.py", False), ("src/export/*", "src/export/**", True),
                 ("src/", "src/x.py", True), ("tests/**", "src/**", False),
                 ("./src/a.py", "src/a.py", True), ("src/ab.py", "src/a.py", False)]
        for a, b, want in cases:
            with self.subTest(a=a, b=b):
                self.assertEqual(og.globs_overlap(a, b), want)


class PlanTests(Base):
    def test_frontier_critical_path_and_width(self):
        # expand -> two migrate batches -> contract, plus an unrelated order
        self.write("01-expand.md", order("01", "Expand", kind="expand", files="src/db/schema.py", status="done"))
        self.write("02-m1.md", order("02", "Migrate billing", "01", "src/billing/**", kind="migrate"))
        self.write("03-m2.md", order("03", "Migrate reports", "01", "src/reports/**", kind="migrate"))
        self.write("04-contract.md", order("04", "Contract", "02, 03", "src/db/schema.py", kind="contract"))
        self.write("05-ui.md", order("05", "UI", "", "src/billing/ui.py", acc="AT1, AT2, AT3"))
        orders, errors, warnings = self.run_check()
        self.assertEqual(errors, [])
        p = og.plan(orders)
        self.assertEqual(p["frontier"], ["02", "03", "05"])
        self.assertEqual(p["critical_path"], ["02", "04"])
        self.assertEqual(p["parallel_now"], ["02", "03"])  # 05 shares src/billing with 02
        self.assertTrue(any("02 and 05" in w for w in warnings))

    def test_all_done(self):
        self.write("01-a.md", order("01", "A", status="done", acc="AT1, AT2, AT3"))
        orders, _, _ = self.run_check()
        self.assertEqual(og.plan(orders), {"frontier": [], "critical_path": [], "parallel_now": []})


class CliTests(Base):
    def cli(self, *args):
        return subprocess.run([sys.executable, str(HERE / "order_graph.py"), str(self.dir), *args],
                              capture_output=True, text=True)

    def test_index_and_exit_codes(self):
        self.write("01-a.md", order("01", "Export one report", files="src/export/**", acc="AT1, AT2"))
        self.write("02-b.md", order("02", "Export link", deps="01", files="src/ui.py", acc="AT3"))
        r = self.cli("--brief", str(self.brief), "--write-index")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Can start now: 01", r.stdout)
        index = (self.dir / "index.md").read_text()
        self.assertIn("W01 --> W02", index)
        self.assertIn("| AT3 | 02 |", index)

    def test_errors_exit_1(self):
        self.write("01-a.md", order("01", "A", acc="AT1"))
        r = self.cli("--brief", str(self.brief), "--json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("AT2 is covered by no work order", r.stdout)

    def test_not_a_folder(self):
        r = subprocess.run([sys.executable, str(HERE / "order_graph.py"), str(self.dir / "nope")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
