---
name: smart-commit
description: Use for every git commit the user asks for ("commit this", "commit my changes", "write a commit message") instead of running git commit directly. Scans staged files for secrets, writes a Conventional Commits message in the repo's style, commits after a yes. Never bypasses hooks or amends.
---

# Commit with a checked message

A commit is permanent history that others read without you there to explain it. This skill
makes sure only the chosen files go in, nothing secret goes with them, and the message says
what changed and why in the form the repo expects. Nothing is committed without a yes.

Script: `python3 <this skill>/scripts/scan_staged.py` (flags staged files; never prints values).
Message rules: [references/message-rules.md](references/message-rules.md).

## Steps

### 1. Check the state
Run `git status --short --branch`. Stop and say why if a rebase, merge, cherry-pick or revert
is in progress (`git rev-parse --git-path` for `rebase-merge`, `rebase-apply`, `MERGE_HEAD`,
`CHERRY_PICK_HEAD`, `REVERT_HEAD`). If on the default branch, mention it once; a local commit
there is the user's call.
Done when: nothing is in progress and the staged and unstaged files are known.

### 2. Settle what goes in
- Something staged: use exactly that. Mention unstaged changes, but do not add them.
- Nothing staged: list the changed files and ask which to stage: names, `all`, or `none`.
  Stage only what was named (`git add -- <files>`); `all` is the only case for `git add -A`.
Done when: the staged set is the one the user chose, and is not empty.

### 3. Scan the staged files
Run `scan_staged.py`. It reports file, line and kind (credential file name, key-shaped string,
file over 1 MB, binary, generated folder), never the matched text.
- Nothing flagged: go on.
- Flagged: stop, show the list, and ask: unstage those files (`git restore --staged -- <file>`),
  keep them (the user says each is safe), or cancel. Never open a flagged credential file.
Done when: every flagged file is unstaged or cleared by the user by name.

### 4. Learn the repo's style
- Rules: `commitlint.config.*`, `.commitlintrc*`, `CONTRIBUTING.md`, and the commit rules in
  `CLAUDE.md` or `AGENTS.md` (types allowed, scope names, subject case, required or forbidden
  trailers).
- Habits: `git log --format=%s -15` for scope names, casing and whether bodies are used.
Repo rules win over [message-rules.md](references/message-rules.md) where they differ.
Done when: the type list, scope convention and trailer rule for this repo are known.

### 5. Check whether it is one change
Group the staged files by purpose. If they hold two or more unrelated changes (a refactor in
one module and a new feature in another; a dependency bump next to a bug fix), propose a split:
each group's files and a one-line subject. On yes:
1. `git restore --staged -- .`, then `git add -- <group 1 files>`.
2. Run steps 6-8 for group 1, then stage group 2 and repeat.
Whole files only. If one file holds both changes, say so and commit it once.
Done when: the user chose one commit or a split.

### 6. Draft the message
Follow [message-rules.md](references/message-rules.md) and step 4: one type, optional scope,
imperative subject of 72 characters or fewer, a body only when the change needs a why.
Footers: `BREAKING CHANGE:` when a public name, route, flag or format is removed or renamed;
`Refs #<n>` when the branch name or conversation names an issue. No trailer unless the repo
requires one or the user asks.
Done when: a message exists that fits the repo's rules.

### 7. Preview
Show the staged files (`git diff --cached --stat`) and the message in a code block. Ask: `yes`
to commit, `edit`, or `no`. On `edit`, change only what was asked and show it again.
Done when: the user said `yes` or `no`.

### 8. Commit
Write the message to a temporary file outside the repo and run `git commit -F <file>`.
- **Hook fails:** show its output. Propose the fix; apply it only on a yes, stage the same
  files again, and run a new `git commit` (never `--amend`).
- **Signing fails:** show the error and stop. Never turn signing off.
Then show `git log -1 --format='%h %s'`, and whether the commit is signed
(`git cat-file commit HEAD` has a `gpgsig` line).
Done when: the commit hash is shown, or the failure is reported.

## Never
- Commit before the `yes` in step 7, or stage files the user did not choose.
- Use `--no-verify`, `-n`, `--no-gpg-sign`, `-c commit.gpgsign=false` or `--amend`.
- Print or quote the contents of a flagged file.
- Push. Committing is local; pushing is a separate request.
