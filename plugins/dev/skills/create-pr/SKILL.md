---
name: create-pr
description: Use when asked to open, raise or create a pull request. Builds the title and body from the real commits and diff, runs the repo's own checks, and pushes and opens the PR only after an explicit yes. Not for reviewing a PR; that is review-pr.
---

# Create a pull request

A PR is read by someone who did not write the change. This skill writes it for that reader,
from what git actually shows, and changes nothing on the remote until the user says yes.

Optional arguments, in any order: `branch=<target>` (default: the repo's default branch),
`title="<title>"` (used as given), `draft=yes` (default: ready for review), `brief=<path or #issue>`
(the brief, work order or blueprint this PR delivers).

## Steps

### 1. Work out where the PR goes
Run in parallel: `git branch --show-current`, `gh repo view --json nameWithOwner,defaultBranchRef`,
`git rev-parse --abbrev-ref --symbolic-full-name @{u}` (fails when there is no upstream).
- Source equals target: stop, there is nothing to merge.
- Source is the default branch or a protected one
  (`gh api repos/<owner>/<repo>/branches?protected=true -q '.[].name'`): stop and ask before going on.
- Note whether the branch has an upstream and how many commits it is ahead of it
  (`git rev-list --count @{u}..HEAD`).
Done when: source, target, and the push state (no upstream, ahead by N, or up to date) are known.

### 2. Read what changed
`git fetch origin <target>`, then `git log origin/<target>..HEAD --no-merges --format='%h %s%n%b'`,
`git diff --stat origin/<target>...HEAD` and the full `git diff origin/<target>...HEAD`.
- No commits ahead: stop and say so.
- Collect ticket references from the messages (`#123`, `Closes #45`, a full issue URL).
- Find what this PR delivers: the `brief=` argument; else a file under `docs/briefs/`,
  `docs/work-orders/` or `docs/blueprints/` that the diff adds or changes, or whose name matches
  the branch. Read its goal and acceptance tests (or criteria).
- Note breaking changes: `BREAKING CHANGE:` or `!:` in a message, or removed or renamed public
  names, routes, flags or config keys in the diff.
Done when: the commit list, file summary, references, breaking changes and the brief (or its
absence) are written down.

### 3. Check signatures when the target requires them
`gh api repos/<owner>/<repo>/rules/branches/<target>` lists the rules on the target. If one has
`"type": "required_signatures"`, find commits with no signature:
`for c in $(git rev-list origin/<target>..HEAD); do git cat-file commit $c | grep -q '^gpgsig' || echo $c; done`
(local verification is not needed; the header is enough).
Done when: the result is "not required", "all signed", or a list of unsigned commits for the preview.

### 4. Run the repo's own checks
Find the commands the repo already uses, as described in
[references/checks.md](references/checks.md), and run them in this order: lint, typecheck, test,
build. Never invent a command. If one fails, show its error output and stop: the PR is not
opened while checks fail.
Done when: every check is marked passed, or skipped with the reason (for example "no lint script").

### 5. Look for secrets in the added lines
Scan only lines starting with `+` in the diff for key-shaped text: private key blocks
(`-----BEGIN ... PRIVATE KEY-----`), `AKIA` followed by 16 capitals or digits, `ghp_`, `gho_`,
`github_pat_`, `sk-` followed by 20+ characters, `xox[bp]-`, and `password`, `secret` or `token`
assigned a literal string. Any match: show the file and line with the value masked, and stop.
Done when: the scan found nothing, or the user has removed the match and the scan is clean.

### 6. Pick labels the repo already has
`gh label list --json name -q '.[].name'`. Map the change type to a label only if that label
exists: new feature to `enhancement`, fix to `bug`, docs-only to `documentation`, breaking change
to a label containing "breaking". Never create a label.
Done when: the label list is final, possibly empty.

### 7. Write the title and body
Title: imperative, at most 72 characters, from the single commit or the common theme of several.
Keep a conventional prefix only if the repo's commits use them. Body: follow
[references/body-template.md](references/body-template.md), in the plain sentences of
[docsmith's rules](../docsmith/references/rules.md). Every statement comes from steps 2-5;
anything only the author knows is left as a `TODO:` line for them. Add no tool or AI
attribution unless the repo's own instructions ask for it.
Done when: title and body are written and every section in the template is filled or removed.

### 8. Show the preview and wait for an answer
Count the comments the change adds: run `python3 <this skill's folder>/../prune-comments/scripts/prune_comments.py list --base origin/<target>`
and read "N added by the change" in its first line. Over 15: add one line above the question, "This
change adds N comments. Reply `prune` to have `prune-comments` go through them first." 15 or fewer, or
the script did not run: say nothing about it. Never edit a comment in this skill.

Show, in this order: from and into, the push command if one is needed
(`git push -u origin <source>`), draft or ready, labels, check results, unsigned commits if any,
title, body. Then ask: reply `yes` to push and open it, `edit title`, `edit body`, `draft`, or
`no`. On `prune`: run the `prune-comments` skill; when its edits are committed (with the user's yes),
start again at step 2. Apply edits, show the preview again, and ask again.
Done when: the user answered `yes` or `no`. On `no`, stop and say nothing was pushed or opened.

### 9. Push and open
After `yes` only:
1. If the branch has no upstream or is ahead, run the push command shown in the preview. Never
   force. If the push is rejected, show the error and stop; do not pull, rebase or retry.
2. Save the body in a temp file and run
   `gh pr create --base <target> --head <source> --title "<title>" --body-file <file>`, adding
   `--draft` and one `--label` per label when set.
3. If `gh` rejects a label, run it once more without labels and say which label was dropped.
Done when: `gh` returned a PR URL, or an error that is shown in full.

### 10. Report
Give the URL. If commits are unsigned and the target requires signatures, say the PR must be
merged with squash (GitHub signs the squash commit). Suggest running `review-pr` on it next,
with `brief=<path>` when step 2 found one, so its brief lens checks the acceptance tests.
Done when: the user has the URL and any merge warning.

## Never
- Push or open anything before an explicit `yes` in step 8.
- Force-push, amend, rebase or skip hooks (`--no-verify`) as part of this skill.
- Put a secret, an internal hostname or a customer name from the diff into the title or body.
