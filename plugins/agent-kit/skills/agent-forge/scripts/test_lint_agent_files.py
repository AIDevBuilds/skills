#!/usr/bin/env python3
"""Tests for lint_agent_files.py. Run: python3 test_lint_agent_files.py"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lint_agent_files as lint  # noqa: E402

GOOD_AGENT = """---
name: note-checker
description: Use when a note needs checking before it is filed. Returns PASS or a list of fixes.
tools: Read
model: claude-sonnet-5-5
---

## Steps
### 1. Read the note
Read it.
Done when: the note is read.
"""

GOOD_SKILL = """---
name: file-notes
description: Use when filing a checked note. Moves it to the right folder.
---

# File notes

## Steps
### 1. Pick the folder
See [the rules](references/rules.md).
Done when: the folder is named.
"""


class LintTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".claude/agents").mkdir(parents=True)
        (self.root / ".claude/skills/file-notes/references").mkdir(parents=True)
        (self.root / ".claude/skills/file-notes/references/rules.md").write_text("# Rules\n")

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self, rel, text):
        return sorted(f.code for f in lint.lint_text(rel, text, self.root))

    def test_good_files_are_clean(self):
        self.assertEqual(self.codes(".claude/agents/note-checker.md", GOOD_AGENT), [])
        self.assertEqual(self.codes(".claude/skills/file-notes/SKILL.md", GOOD_SKILL), [])

    def test_missing_frontmatter(self):
        self.assertEqual(self.codes(".claude/agents/x.md", "# no frontmatter\n"), ["WA01"])

    def test_bad_and_mismatched_names(self):
        self.assertIn("WA02", self.codes(".claude/agents/Note.md", GOOD_AGENT.replace("note-checker", "Note_Checker")))
        self.assertIn("WA02", self.codes(".claude/agents/claude-x.md", GOOD_AGENT.replace("note-checker", "claude-x")))
        self.assertIn("WA03", self.codes(".claude/agents/other.md", GOOD_AGENT))

    def test_description_rules(self):
        self.assertIn("WA04", self.codes(".claude/agents/note-checker.md",
                                         GOOD_AGENT.replace("description: Use", "description: " + "x" * 1100 + " Use")))
        long = GOOD_AGENT.replace("Returns PASS", "Returns PASS " + "and more " * 40)
        self.assertIn("WA10", self.codes(".claude/agents/note-checker.md", long))
        vague = GOOD_AGENT.replace("Use when a note needs checking before it is filed.", "A helpful note tool.")
        self.assertIn("WA11", self.codes(".claude/agents/note-checker.md", vague))
        first = GOOD_AGENT.replace("Returns PASS", "I return PASS")
        self.assertIn("WA12", self.codes(".claude/agents/note-checker.md", first))

    def test_agent_model_and_tools(self):
        self.assertIn("WA14", self.codes(".claude/agents/note-checker.md", GOOD_AGENT.replace("claude-sonnet-5-5", "opus")))
        self.assertIn("WA14", self.codes(".claude/agents/note-checker.md", GOOD_AGENT.replace("claude-sonnet-5-5", "inherit")))
        self.assertIn("WA15", self.codes(".claude/agents/note-checker.md", GOOD_AGENT.replace("tools: Read\n", "")))

    def test_budget(self):
        self.assertIn("WA13", self.codes(".claude/agents/note-checker.md", GOOD_AGENT + "line\n" * 120))
        self.assertNotIn("WA13", self.codes(".claude/skills/file-notes/SKILL.md", GOOD_SKILL + "line\n" * 120))

    def test_broken_link_ignores_urls_anchors_and_code(self):
        broken = GOOD_SKILL.replace("references/rules.md", "references/gone.md")
        self.assertIn("WA05", self.codes(".claude/skills/file-notes/SKILL.md", broken))
        fine = GOOD_SKILL + "\n[web](https://example.com) [here](#steps) `[x](nope.md)`\n```\n[y](nope.md)\n```\n"
        self.assertNotIn("WA05", self.codes(".claude/skills/file-notes/SKILL.md", fine))

    def test_step_without_done_line(self):
        text = GOOD_SKILL + "\n### 2. Move it\nMove the file.\n\n## Notes\n"
        self.assertEqual(self.codes(".claude/skills/file-notes/SKILL.md", text), ["WA16"])

    def test_reference_rules(self):
        rel = ".claude/skills/file-notes/references/long.md"
        self.assertIn("WA17", self.codes(rel, "# Long\n" + "x\n" * 120))
        self.assertNotIn("WA17", self.codes(rel, "# Long\n## Contents\n" + "x\n" * 120))
        self.assertIn("WA18", self.codes(rel, "See [rules](rules.md).\n"))

    def test_em_dash(self):
        self.assertIn("WA19", self.codes(".claude/skills/file-notes/SKILL.md", GOOD_SKILL + "A — B\n"))

    def test_default_files_include_plugins(self):
        for rel in ("plugins/kit/agents/a.md", "plugins/kit/skills/b/SKILL.md", "skills/c/references/d.md"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text("x")
        found = lint.default_files(self.root)
        for rel in ("plugins/kit/agents/a.md", "plugins/kit/skills/b/SKILL.md", "skills/c/references/d.md"):
            self.assertIn(rel, found)

    def test_strict_exit_codes(self):
        agent = self.root / ".claude/agents/note-checker.md"
        agent.write_text(GOOD_AGENT.replace("claude-sonnet-5-5", "opus"))
        args = ["--root", str(self.root), str(agent)]
        self.assertEqual(lint.main(args), 0)
        self.assertEqual(lint.main(["--strict"] + args), 1)
        agent.write_text("# nothing\n")
        self.assertEqual(lint.main(args), 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
