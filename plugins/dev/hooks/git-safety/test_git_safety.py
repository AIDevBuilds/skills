"""Tests for git-safety. Run: python3 -m unittest test_git_safety.py (from this folder)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from git_safety import evaluate  # noqa: E402

BLOCK = [
    # force and destructive pushes
    "git push -f",
    "git push --force origin feature",
    "git push --force-with-lease origin feature",
    "git push --forc origin feature",
    "git push -uf origin feature",
    "git push origin +feature",
    "git push origin main --force",
    "git push --delete origin old-branch",
    "git push -d origin v1.0",
    "git push origin :old-branch",
    "git push --mirror backup",
    "git push --prune origin",
    # discarding work
    "git reset --hard",
    "git reset --hard origin/main",
    "git reset --merge HEAD~1",
    "git reset --keep HEAD~1",
    "git clean -f",
    "git clean -fd",
    "git clean -xdf",
    "git clean --force -d",
    "git checkout -- src/app.py",
    "git checkout .",
    "git checkout -f main",
    "git checkout HEAD~2 src/app.py",
    "git checkout main -- .",
    "git checkout --pathspec-from-file=paths.txt",
    "git switch --discard-changes main",
    "git switch -f main",
    "git restore src/app.py",
    "git restore .",
    "git restore --worktree --staged src/app.py",
    "git restore -SW src/app.py",
    "git stash drop",
    "git stash drop stash@{1}",
    "git stash clear",
    # deleting refs and history
    "git branch -D feature",
    "git branch -d -f feature",
    "git branch --delete --force feature",
    "git tag -d v1.0",
    "git reflog expire --expire=now --all",
    "git reflog delete HEAD@{1}",
    "git filter-branch --tree-filter 'rm -f secrets.txt' HEAD",
    "git filter-repo --path secrets.txt --invert-paths",
    "git update-ref -d refs/heads/feature",
    "git worktree remove --force ../wt",
    # aliases that hide a shell command
    "git -c alias.nuke='!rm -rf .' nuke",
    "git config alias.wipe '!git reset --hard'",
    "git config --global alias.wipe \"!git clean -fdx\"",
    # spelled differently: global options, wrappers, chains, substitutions
    "git -C ../other reset --hard",
    "git --no-pager -c core.quotepath=off reset --hard",
    "/usr/bin/git reset --hard",
    "cd repo && git reset --hard",
    "git status; git clean -fd",
    "true || git push -f",
    "bash -c 'git push -f origin main'",
    "sh -c \"git reset --hard\"",
    "zsh -lc 'git clean -fdx'",
    "sudo git reset --hard",
    "env GIT_DIR=.git git reset --hard",
    "GIT_TRACE=1 git push --force",
    "echo main | xargs git branch -D",
    "timeout 30 git push -f",
    "eval 'git reset --hard'",
    "echo $(git stash clear)",
    "x=`git branch -D feature`",
    "bash <<EOF\ngit reset --hard\nEOF",
    "git status &&\ngit reset --hard",
]

ALLOW = [
    "git status",
    "git log --oneline -5",
    "git diff HEAD~1",
    "git add -A",
    "git commit -m 'fix: handle empty input'",
    "git push",
    "git push origin main",
    "git push -u origin feature",
    "git push --follow-tags",
    "git push --tags",
    "git fetch --prune",
    "git pull --rebase",
    "git reset",
    "git reset HEAD~1",
    "git reset --soft HEAD~1",
    "git reset --mixed HEAD~1",
    "git reset -- src/app.py",
    "git clean -n",
    "git clean -nfd",
    "git clean --dry-run -fd",
    "git checkout main",
    "git checkout -b feature",
    "git checkout -b feature origin/main",
    "git checkout -t origin/feature",
    "git checkout main 2>/dev/null",
    "git switch main",
    "git switch -c feature",
    "git restore --staged src/app.py",
    "git restore -S .",
    "git stash",
    "git stash pop",
    "git stash list",
    "git branch -d feature",
    "git branch -f feature main",
    "git tag v1.0",
    "git tag -a v1.0 -m 'release 1.0'",
    "git reflog",
    "git worktree remove ../wt",
    "git config user.name 'A Person'",
    "git config alias.st status",
    "git -c core.pager=cat log",
    "git rebase main",
    "git merge feature",
    "git reset --help",
    # mentions, not runs
    "echo 'never run git push -f'",
    "grep -rn 'git reset --hard' docs/",
    "cat <<EOF > notes.md\ngit reset --hard\ngit push -f\nEOF",
    "printf '%s\\n' 'git clean -fdx'",
    "gh pr create --title 'Block git push -f'",
    "# git reset --hard",
    "ls -la",
    "",
]


class TableTests(unittest.TestCase):
    def test_table_is_big_enough(self):
        self.assertGreaterEqual(len(BLOCK) + len(ALLOW), 60)

    def test_blocks(self):
        for cmd in BLOCK:
            with self.subTest(cmd=cmd):
                verdict, reason = evaluate(cmd)
                self.assertEqual(verdict, "deny", cmd)
                self.assertIn("git-safety blocked", reason)

    def test_allows(self):
        for cmd in ALLOW:
            with self.subTest(cmd=cmd):
                self.assertEqual(evaluate(cmd)[0], "ok", cmd)

    def test_reason_names_a_safer_way(self):
        _, reason = evaluate("git reset --hard origin/main")
        self.assertIn("git stash", reason)
        _, reason = evaluate("git branch -D feature")
        self.assertIn("git branch -d", reason)
        _, reason = evaluate("git clean -fd")
        self.assertIn("git clean -n", reason)


class SettingsTests(unittest.TestCase):
    def test_off(self):
        self.assertEqual(evaluate("git reset --hard", mode="off")[0], "ok")

    def test_allowlist(self):
        verdict, note = evaluate("git push --force-with-lease origin feature", allow=r"--force-with-lease origin feature$")
        self.assertEqual(verdict, "allow-listed")
        self.assertIn("GIT_SAFETY_ALLOW", note)

    def test_allowlist_does_not_leak(self):
        self.assertEqual(evaluate("git push -f origin main", allow=r"feature")[0], "deny")

    def test_bad_allow_regex_still_blocks(self):
        self.assertEqual(evaluate("git reset --hard", allow="(")[0], "deny")

    def test_unparseable_with_git_is_denied(self):
        verdict, reason = evaluate("git commit -m 'unbalanced")
        self.assertEqual(verdict, "deny")
        self.assertIn("could not parse", reason)

    def test_unparseable_without_git_is_allowed(self):
        self.assertEqual(evaluate("echo 'unbalanced")[0], "ok")


class StrictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = cls.tmp.name
        run = lambda *a: subprocess.run(["git", "-C", cls.repo, *a], check=True, capture_output=True)  # noqa: E731
        run("init", "-q", "-b", "main")
        run("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "init")
        run("branch", "feature")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def strict(self, cmd):
        return evaluate(cmd, mode="strict", cwd=self.repo)[0]

    def test_strict_blocks_writes(self):
        for cmd in ["git commit -m x", "git push", "git push origin feature", "git rebase main",
                    "git cherry-pick abc123", "git revert HEAD", "git am patch.mbox",
                    "git merge feature", "git pull", "git reset --hard"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.strict(cmd), "deny")

    def test_strict_allows_reads_and_branch_work(self):
        for cmd in ["git status", "git diff", "git log", "git add -A", "git switch -c work",
                    "git stash"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.strict(cmd), "ok")

    def test_strict_merge_off_the_default_branch_is_allowed(self):
        subprocess.run(["git", "-C", self.repo, "switch", "-q", "feature"], check=True)
        try:
            self.assertEqual(self.strict("git merge main"), "ok")
        finally:
            subprocess.run(["git", "-C", self.repo, "switch", "-q", "main"], check=True)

    def test_default_mode_allows_commit_and_plain_push(self):
        self.assertEqual(evaluate("git commit -m x", cwd=self.repo)[0], "ok")
        self.assertEqual(evaluate("git push origin main", cwd=self.repo)[0], "ok")


class HookTests(unittest.TestCase):
    def run_hook(self, payload, **env):
        full_env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_SAFETY_", "GIT_GUARDRAILS_"))}
        full_env.update(env)
        return subprocess.run([sys.executable, str(HERE / "git_safety.py")],
                              input=payload if isinstance(payload, str) else json.dumps(payload),
                              capture_output=True, text=True, env=full_env)

    def test_deny_output(self):
        out = self.run_hook({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                             "tool_input": {"command": "git push -f origin main"}})
        self.assertEqual(out.returncode, 0)
        data = json.loads(out.stdout)["hookSpecificOutput"]
        self.assertEqual(data["hookEventName"], "PreToolUse")
        self.assertEqual(data["permissionDecision"], "deny")
        self.assertIn("force push", data["permissionDecisionReason"])

    def test_skill_shell_event_name_is_echoed(self):
        out = self.run_hook({"hook_event_name": "PreSkillShellCommand",
                             "tool_input": {"command": "git clean -fd"}})
        self.assertEqual(json.loads(out.stdout)["hookSpecificOutput"]["hookEventName"], "PreSkillShellCommand")

    def test_silent_when_fine(self):
        out = self.run_hook({"tool_input": {"command": "git status"}})
        self.assertEqual((out.returncode, out.stdout), (0, ""))

    def test_allowlisted_shows_a_note(self):
        out = self.run_hook({"tool_input": {"command": "git reset --hard"}}, GIT_SAFETY_ALLOW="reset --hard$")
        self.assertIn("GIT_SAFETY_ALLOW", json.loads(out.stdout)["systemMessage"])

    def test_mode_from_env(self):
        out = self.run_hook({"tool_input": {"command": "git reset --hard"}}, GIT_SAFETY_MODE="off")
        self.assertEqual(out.stdout, "")

    def test_old_setting_names_still_work(self):
        out = self.run_hook({"tool_input": {"command": "git reset --hard"}}, GIT_GUARDRAILS_MODE="off")
        self.assertEqual(out.stdout, "")
        out = self.run_hook({"tool_input": {"command": "git reset --hard"}}, GIT_GUARDRAILS_ALLOW="reset --hard$")
        self.assertIn("systemMessage", json.loads(out.stdout))

    def test_new_setting_name_wins(self):
        out = self.run_hook({"tool_input": {"command": "git reset --hard"}},
                            GIT_SAFETY_MODE="default", GIT_GUARDRAILS_MODE="off")
        self.assertEqual(json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_bad_payloads_are_ignored(self):
        for payload in ["not json", "[]", json.dumps({"tool_input": "x"}), json.dumps({})]:
            with self.subTest(payload=payload):
                out = self.run_hook(payload)
                self.assertEqual((out.returncode, out.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
