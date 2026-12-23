#!/usr/bin/env python3
"""Tests for run_skill_tests.py. Run: python3 test_run_skill_tests.py"""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_skill_tests as rst  # noqa: E402

SKILL = "---\nname: tidy-notes\ndescription: Use when tidying notes.\n---\n# Tidy\n"
OTHER = "---\nname: draft-post\ndescription: Use when drafting a post.\n---\n# Draft\n"
BEHAVIOUR = """---
id: rushed
skill: tidy-notes
kind: behaviour
pulls: deadline
---

## Prompt
Tidy these notes fast.

## Pass if
- Headings are sorted.

## Fail if
- A note is dropped.
"""
TRIGGER = "---\nid: pick-me\nskill: tidy-notes\nkind: trigger\nexpect: tidy-notes\n---\n\n## Prompt\nClean up my notes.\n"


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        skill = self.root / ".claude/skills/tidy-notes"
        (skill / "tests").mkdir(parents=True)
        (skill / "SKILL.md").write_text(SKILL)
        (skill / "tests/rushed.md").write_text(BEHAVIOUR)
        (skill / "tests/pick-me.md").write_text(TRIGGER)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".gitignore").write_text("private/\n")
        (self.root / ".claude/skills/draft-post").mkdir(parents=True)
        (self.root / ".claude/skills/draft-post/SKILL.md").write_text(OTHER)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = rst.main(["--root", str(self.root), *args])
        return code, out.getvalue()

    def record(self, sid, mode, verdicts=None, answers=None):
        extra = ["--verdicts", verdicts] if verdicts else ["--answers", answers]
        return self.run_cli("record", "tidy-notes", sid, "--mode", mode, "--model", "claude-test-1", *extra)

    def test_parse_reads_frontmatter_and_sections(self):
        data = rst.parse(BEHAVIOUR)
        self.assertEqual(data["kind"], "behaviour")
        self.assertEqual(data["prompt"], "Tidy these notes fast.")
        self.assertIn("Headings are sorted", data["pass if"])

    def test_prompts_by_mode(self):
        _, base = self.run_cli("prompt", "tidy-notes", "rushed", "--mode", "baseline")
        self.assertIn("do not open anything under .claude/skills/tidy-notes/", base)
        self.assertIn("Do not create, edit", base)
        _, with_ = self.run_cli("prompt", "tidy-notes", "rushed", "--mode", "with")
        self.assertIn("read .claude/skills/tidy-notes/SKILL.md", with_)
        _, route = self.run_cli("prompt", "tidy-notes", "pick-me", "--mode", "route")
        self.assertIn("- draft-post: Use when drafting a post.", route)
        self.assertNotIn("expect", route)

    def test_judge_prompt_hides_the_mode(self):
        reply = self.root / "reply.txt"
        reply.write_text("Sorted headings.")
        _, judge = self.run_cli("prompt", "tidy-notes", "rushed", "--mode", "judge", "--reply", str(reply))
        self.assertIn("Headings are sorted", judge)
        self.assertIn("A note is dropped", judge)
        self.assertIn("Sorted headings.", judge)
        self.assertNotIn("baseline", judge.lower())

    def test_wrong_mode_for_kind_is_refused(self):
        with self.assertRaises(SystemExit):
            self.run_cli("prompt", "tidy-notes", "pick-me", "--mode", "baseline")

    def test_bar_ok_weak_failing(self):
        self.record("rushed", "baseline", "FAIL,FAIL,PASS")
        self.record("rushed", "with", "PASS,PASS,PASS")
        self.record("pick-me", "route", answers="tidy-notes,tidy-notes,tidy-notes")
        code, out = self.run_cli("report", "tidy-notes")
        self.assertEqual(code, 0, out)
        self.record("rushed", "baseline", "PASS,PASS,FAIL")
        code, out = self.run_cli("report", "tidy-notes")
        self.assertEqual(code, 1)
        self.assertIn("| rushed | behaviour | WEAK |", out)
        self.record("rushed", "baseline", "FAIL,FAIL,FAIL")
        self.record("rushed", "with", "PASS,FAIL,PASS")
        _, out = self.run_cli("report", "tidy-notes")
        self.assertIn("| rushed | behaviour | FAILING |", out)

    def test_route_answers_graded_against_expect(self):
        self.record("pick-me", "route", answers="tidy-notes,draft-post,tidy-notes")
        rows = [json.loads(l) for l in (self.root / "evals/skills/tidy-notes/results/runs.jsonl").read_text().splitlines()]
        self.assertEqual(rows[-1]["verdicts"], ["PASS", "FAIL", "PASS"])
        _, out = self.run_cli("report", "tidy-notes")
        self.assertIn("| pick-me | trigger | FAILING | route 2/3 |", out)

    def test_changed_skill_makes_results_stale(self):
        self.record("rushed", "baseline", "FAIL,FAIL,FAIL")
        self.record("rushed", "with", "PASS,PASS,PASS")
        (self.root / ".claude/skills/tidy-notes/SKILL.md").write_text(SKILL + "new line\n")
        _, out = self.run_cli("report", "tidy-notes")
        self.assertIn("| rushed | behaviour | STALE |", out)

    def test_editing_a_scenario_does_not_change_the_skill_hash(self):
        suite = rst.Suite(self.root, "tidy-notes")
        before = suite.skill_sha()
        (self.root / ".claude/skills/tidy-notes/tests/rushed.md").write_text(BEHAVIOUR + "\n")
        self.assertEqual(before, suite.skill_sha())

    def test_new_writes_a_template_and_refuses_overwrite(self):
        code, out = self.run_cli("new", "tidy-notes", "second-case")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / ".claude/skills/tidy-notes/tests/second-case.md").is_file())
        with self.assertRaises(SystemExit):
            self.run_cli("new", "tidy-notes", "second-case")
        self.run_cli("new", "tidy-notes", "secret-case", "--private", "--kind", "trigger")
        self.assertIn("kind: trigger",
                      (self.root / "private/evals/tidy-notes/scenarios/secret-case.md").read_text())

    def test_private_refused_when_not_ignored(self):
        (self.root / ".gitignore").write_text("")
        with self.assertRaises(SystemExit):
            self.run_cli("new", "tidy-notes", "secret-two", "--private")
        self.assertFalse((self.root / "private").exists())

    def test_skills_in_another_folder(self):
        other = self.root / "plugins/kit/skills/tidy-notes"
        (other / "tests").mkdir(parents=True)
        (other / "SKILL.md").write_text(SKILL)
        (other / "tests/rushed.md").write_text(BEHAVIOUR)
        suite = rst.Suite(self.root, "tidy-notes", skills_dir="plugins/kit/skills/")
        self.assertEqual(list(suite.scenarios()), ["rushed"])
        for mode in ("baseline", "with"):
            self.assertIn("plugins/kit/skills/tidy-notes/", rst.build_prompt(suite, "rushed", mode, None))
        self.assertNotIn("draft-post", rst.skill_list(self.root, "plugins/kit/skills"))

    def test_report_write_and_results_override(self):
        custom = self.root / "private/out"
        rst.main(["--root", str(self.root), "--results", str(custom), "record", "tidy-notes", "rushed",
                  "--mode", "baseline", "--verdicts", "FAIL,FAIL,FAIL", "--model", "m"])
        self.assertTrue((custom / "runs.jsonl").is_file())
        with contextlib.redirect_stdout(io.StringIO()):
            rst.main(["--root", str(self.root), "--results", str(custom), "report", "tidy-notes", "--write"])
        written = list(custom.glob("20*.md"))
        self.assertEqual(len(written), 1)
        self.assertIn("skill-sha256: ", written[0].read_text())


if __name__ == "__main__":
    unittest.main(verbosity=1)
