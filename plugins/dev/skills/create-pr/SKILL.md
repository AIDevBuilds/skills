---
name: create-pr
description: Raise a GitHub pull request from the current branch: reads the commits and diff ahead of the target, runs the repo's own lint and build, drafts the title, description and labels, and runs gh pr create only after you approve. Use when asked to open, raise or create a PR.
---

# Create PR Skill

## Trigger
`/create-pr [branch=<target>] [title=<title>] [draft=true]`

## Description
Detects the current branch, analyses all commits and diffs ahead of a target branch, auto-generates a polished PR title and description, confirms with the user, then raises the PR via `gh pr create`. Outputs the live PR URL on success.

## Parameter Parsing

Parse the raw argument string for these optional key=value tokens (order does not matter, all are optional):

| Token | Type | Default | Example |
|---|---|---|---|
| `branch` | string | `main` | `branch=develop` |
| `title` | string | *(auto-generate)* | `title="Fix login bug"` |
| `draft` | boolean | `false` | `draft=true` |

Anything not matching a known key is ignored. If a `title` is supplied, skip title generation in Step 5 and use it verbatim.

## Instructions

Follow every step in order. Do not run `gh pr create` until the user explicitly approves in Step 6.

---

### Step 1 — Resolve context

Run all three commands in parallel:

```bash
git branch --show-current
gh repo view --json nameWithOwner,defaultBranchRef -q '"Repo: \(.nameWithOwner) | Default branch: \(.defaultBranchRef.name)"'
git remote -v
```

- Store the current branch as `SOURCE_BRANCH`.
- If `SOURCE_BRANCH` is the same as `TARGET_BRANCH`, stop and tell the user they are already on the target branch — a PR cannot be raised.
- If `SOURCE_BRANCH` is `main`, `master`, `develop`, or `staging`, warn the user ("You are on `SOURCE_BRANCH` — are you sure you want to raise a PR from this branch?") and wait for confirmation before continuing.

---

### Step 2 — Fetch commits and diff

Run both commands in parallel (substituting resolved values):

```bash
git log origin/<TARGET_BRANCH>...HEAD --oneline --no-merges
git diff origin/<TARGET_BRANCH>...HEAD
```

If `git log` returns no commits, stop and tell the user there is nothing ahead of `<TARGET_BRANCH>` to PR.

Also run:
```bash
git log origin/<TARGET_BRANCH>...HEAD --oneline --no-merges | wc -l
```
Store the commit count. If it exceeds 50, note in the PR description that the review covers a large changeset.

---

### Step 3 — Detect change type and labels

Read the commit messages and diff to determine the dominant change type. Use this mapping to select labels:

| Commit prefix(es) present | Label to apply |
|---|---|
| `feat`, `feature` | `enhancement` |
| `fix`, `bug` | `bug` |
| `docs` | `documentation` |
| `test`, `tests` | `testing` |
| `refactor` | `refactor` |
| `chore`, `ci`, `build` | `chore` |
| `perf` | `performance` |
| `breaking` anywhere in message body | `breaking change` |

Apply all labels that match — a PR can carry more than one. If no prefix matches, apply no labels.

Also flag `HAS_BREAKING_CHANGE = true` if any commit message contains `BREAKING CHANGE:` or `breaking:` (case-insensitive), or if the diff removes or renames exported symbols/API routes.

---

### Step 4 — Pre-flight checks

Find the repo's own check commands; never invent one. Look, in this order, at: `package.json` scripts (`lint`, `build`, `test`), a `Makefile` (`lint`, `test`, `check`), `pyproject.toml` / `tox.ini` / `noxfile.py`, then the CI workflow in `.github/workflows/`. Use what the repo already runs in CI.

Run the lint command first. If it reports errors (warnings are fine):

- Display the errors clearly to the user.
- Stop and say:

  > "Lint errors found. Fix them before raising a PR."

Do **not** proceed further.

If lint passes, run the build (or test) command. If it exits non-zero:

- Display the relevant error output.
- Stop and say:

  > "Build failed. Fix the errors above before raising a PR."

Do **not** proceed further.

If the repo has no lint or build command at all, say so in the preview (Step 6) instead of skipping silently.

Only if **both lint and build pass** continue to Step 5.

---

### Step 5 — Generate PR title and description

**Title** (skip if the user supplied `title=`):
- Imperative mood, ≤72 characters.
- If there is one commit: derive from that commit's subject.
- If there are multiple commits: synthesise a title that captures the overall theme.
- Prefix with the detected type if unambiguous: e.g. `feat(auth): add OAuth2 login`.

**Description** — always generate, structured exactly as follows:

```markdown
## Summary

<2–4 sentences: what this PR does and why it exists. Focus on motivation and outcome, not the mechanics.>

## Changes Made

<Bullet list of logical changes — group related file changes together. Do NOT list every file; describe what changed at a feature/module level.>

- 
- 

## Testing Done

<Describe how this was verified. If no tests exist, state that explicitly and note any manual testing steps.>

## Screenshots

<!-- Add screenshots or recordings here if the PR includes UI changes. Remove this section if not applicable. -->

## Breaking Changes

<If HAS_BREAKING_CHANGE is true: describe what breaks, what callers must update, and any migration steps.>
<If HAS_BREAKING_CHANGE is false: write "None.">
```

---

### Step 6 — Present for approval

Show a preview panel:

```
─────────────────────────────────────────
  PR PREVIEW
─────────────────────────────────────────
  From : SOURCE_BRANCH
  Into : TARGET_BRANCH
  Draft: yes / no
  Labels: label1, label2  (or "none")

  Title:
  <generated title>

  Description:
  <full generated description>
─────────────────────────────────────────
```

Then ask:

> "Ready to create this PR? Reply `yes` to create, `edit title`, `edit description`, or `no` to cancel."

**If `edit title`:** ask for the new title, update it, re-display the preview, ask again.
**If `edit description`:** ask what to change (the user may provide a full replacement or specific edits), regenerate, re-display, ask again.
**If `no` or cancel:** stop. Tell the user no PR was created.
**If `yes`:** proceed to Step 7.

---

### Step 7 — Create the PR

Build the `gh pr create` command from the confirmed values:

```bash
gh pr create \
  --base <TARGET_BRANCH> \
  --head <SOURCE_BRANCH> \
  --title "<confirmed title>" \
  --body "$(cat <<'EOF'
<confirmed description>
EOF
)" \
  [--draft]               # include only if draft=true \
  [--label "label1" --label "label2"]  # include only if labels were detected
```

Run the command and capture its output.

---

### Step 8 — Report outcome

**On success:**
Display:
```
PR created successfully.
URL: <PR URL from gh output>
```

**On failure** (non-zero exit or error in output):
Show the raw error from `gh` and suggest common fixes:
- Not authenticated → `gh auth login`
- Branch not pushed → `git push -u origin <SOURCE_BRANCH>` then retry
- Label does not exist on the repo → re-run without `--label` flags

---

## Constraints

- Never run `gh pr create` before receiving explicit `yes` in Step 6.
- Never force-push or modify commits as part of this skill.
- If `gh` is not installed or not authenticated, report the error immediately and stop.
- Do not invent file paths or line numbers — derive everything from actual `git log` and `git diff` output.
- Labels are applied with `--label` flags only if they already exist on the remote repo; if `gh` returns a label error, retry without labels and note this to the user.
