# pr-review-reminder

A `PostToolUse` hook for Bash. When `gh pr create` opens a pull request, it adds one note to
Claude's context: the PR number, its URL, the branch, and the review steps to run before the PR
is handed over for merge. By default that is the `review-pr` skill on the new PR, then the
built-in `/security-review`.

It never blocks anything. It stays silent when the command did not open a PR (it failed, or it
was `--help` or `--web`), when the text only mentions `gh pr create` inside quotes, and when the
payload cannot be read. It reads only the hook payload and the current branch name; no network.

Needs `python3`.

## Settings
Set these in the environment Claude Code runs in, or in `env` in `.claude/settings.json`.

| Variable | Effect |
|---|---|
| `PR_REVIEW_REMINDER=0` | Turn the hook off |
| `PR_REVIEW_STEPS="..."` | Your own review steps; `{n}` becomes the PR number, `{url}` its URL |
| `PR_REVIEW_SKIP_BRANCH_REGEX="^review-"` | No note for branches that match |
| `PR_REVIEW_SKIP_DRAFT=1` | No note for draft PRs |

Example: `PR_REVIEW_STEPS="/code-review on #{n}, then /security-review"`.

## Tests
`python3 test_pr_review_reminder.py`
