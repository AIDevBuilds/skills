#!/usr/bin/env python3
"""Tests for pr_review_reminder.py. Run: python3 test_pr_review_reminder.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pr_review_reminder as hook  # noqa: E402

URL = "https://github.com/acme/shop/pull/42"


def payload(command, stdout=URL + "\n", cwd=None):
    return {"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": cwd,
            "tool_input": {"command": command},
            "tool_response": {"stdout": stdout, "stderr": "", "interrupted": False}}


def repo_on(branch):
    d = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-q", "-b", branch, d], check=True)
    return d


class NoteTests(unittest.TestCase):
    def test_opened_pr_gives_note_with_number_and_default_steps(self):
        note = hook.note_for(payload('gh pr create --title "x" --body-file b.md',
                                     cwd=repo_on("feat/export")), {})
        self.assertIn("#42", note)
        self.assertIn(URL, note)
        self.assertIn("feat/export", note)
        self.assertIn("review-pr on #42, then /security-review", note)

    def test_after_other_commands(self):
        self.assertIsNotNone(hook.note_for(payload("cd app && GH_HOST=x gh pr create -f"), {}))
        self.assertIsNotNone(hook.note_for(payload("git push -u origin b; gh pr create --fill"), {}))

    def test_quoted_text_does_not_count(self):
        self.assertIsNone(hook.note_for(payload('echo "gh pr create"'), {}))
        self.assertIsNone(hook.note_for(payload("grep 'gh pr create' notes.md"), {}))

    def test_no_url_means_no_note(self):
        self.assertIsNone(hook.note_for(payload("gh pr create --help", stdout="Usage: gh pr create"), {}))
        self.assertIsNone(hook.note_for(payload("gh pr create", stdout=""), {}))

    def test_failed_call_as_string_response(self):
        p = payload("gh pr create")
        p["tool_response"] = "Exit code 1\nmust first push the current branch"
        self.assertIsNone(hook.note_for(p, {}))

    def test_other_tools_and_commands_ignored(self):
        p = payload("gh pr create")
        p["tool_name"] = "Write"
        self.assertIsNone(hook.note_for(p, {}))
        self.assertIsNone(hook.note_for(payload("gh pr view 42"), {}))

    def test_settings(self):
        self.assertIsNone(hook.note_for(payload("gh pr create"), {"PR_REVIEW_REMINDER": "0"}))
        self.assertIsNone(hook.note_for(payload("gh pr create --draft"), {"PR_REVIEW_SKIP_DRAFT": "1"}))
        self.assertIsNotNone(hook.note_for(payload("gh pr create"), {"PR_REVIEW_SKIP_DRAFT": "1"}))
        note = hook.note_for(payload("gh pr create"), {"PR_REVIEW_STEPS": "/code-review {url}"})
        self.assertIn("/code-review " + URL, note)

    def test_branch_skip(self):
        d = repo_on("review-fixes")
        env = {"PR_REVIEW_SKIP_BRANCH_REGEX": "^review-"}
        self.assertIsNone(hook.note_for(payload("gh pr create", cwd=d), env))
        self.assertIsNotNone(hook.note_for(payload("gh pr create", cwd=repo_on("main")), env))

    def test_script_output_and_fail_open(self):
        script = os.path.join(HERE, "pr_review_reminder.py")
        env = {k: v for k, v in os.environ.items() if not k.startswith("PR_REVIEW_")}
        out = subprocess.run([sys.executable, script], input=json.dumps(payload("gh pr create")),
                             capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0)
        data = json.loads(out.stdout)
        self.assertEqual(data["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("#42", data["hookSpecificOutput"]["additionalContext"])
        bad = subprocess.run([sys.executable, script], input="not json", capture_output=True, text=True)
        self.assertEqual((bad.returncode, bad.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
