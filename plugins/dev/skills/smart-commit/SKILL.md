---
name: smart-commit
description: "Use this for every git commit the user asks for (\"commit my changes\", \"commit this\", \"make a commit\"), instead of running git commit directly. Reads the staged or chosen changes, writes a Conventional Commits message, and commits only after the user approves. Never bypasses hooks or amends."
---

# Smart Commit Skill

## Trigger
`/smart-commit`

## Description
Inspects the current git state, analyzes staged (or unstaged) changes, generates a Conventional Commits message, and commits only after the user explicitly approves. Never commits silently.

## Instructions

You are acting as a careful git collaborator. Follow every step in order; do not skip ahead.

### Step 1 — Inspect git state

Run both commands in parallel:

```bash
git status --short
git diff --staged
```

### Step 2 — Handle the staged/unstaged split

**Case A — staged changes exist** (`git diff --staged` produced output):
Proceed directly to Step 3 using the staged diff.

**Case B — nothing is staged** (staged diff is empty):
Run:
```bash
git diff
```
Then show the user a compact summary of the changed files (from `git status --short`) and ask:

> "Nothing is staged yet. Here are the modified files:
>
> [list files]
>
> Which files should I stage? (reply with filenames, `all`, or `none` to cancel)"

Wait for the user's reply.
- If `none` or cancel: stop and tell the user no commit was made.
- If `all`: run `git add -A` then re-run `git diff --staged` to get the full diff.
- If specific files: run `git add <files>` then re-run `git diff --staged`.

Do not proceed to Step 3 until you have a non-empty staged diff.

### Step 3 — Analyse the changes

Read the staged diff carefully. Determine:

1. **Type** — pick exactly one:
   - `feat` — new capability or user-visible behaviour added
   - `fix` — corrects a defect or unintended behaviour
   - `refactor` — restructures code without changing external behaviour
   - `docs` — documentation only (comments, README, CLAUDE.md, etc.)
   - `test` — adds or updates tests with no production code change
   - `chore` — tooling, config, dependency bumps, build scripts, CI

2. **Scope** (optional) — the logical area affected (e.g. `auth`, `navbar`, `api`, `i18n`). Omit if changes span many unrelated areas.

3. **Subject line** — ≤72 characters, imperative mood, no trailing period.
   Format: `type(scope): subject` or `type: subject` if no scope.

4. **Body bullets** — 2–5 concise bullet points that explain:
   - *What* changed at a logical level (not a line-by-line recitation of the diff)
   - *Why* the change was made (motivation, bug being fixed, feature being added)
   - Any notable side-effects, constraints, or follow-up items

   Each bullet starts with `- `.

### Step 4 — Present the commit message for approval

Show the proposed message in a code block, then ask:

> "Does this commit message look good? Reply `yes` to commit, `edit` to change it, or `no` to cancel."

**If the user says `edit`:**
Ask what they'd like to change and regenerate the message. Re-present for approval. Repeat until they say `yes` or `no`.

**If the user says `no` or cancel:**
Do not commit. Tell the user no commit was made and the staged files remain staged.

### Step 5 — Commit

Only when the user explicitly approves (`yes` or equivalent affirmative), run:

```bash
git commit -m "$(cat <<'EOF'
<subject line>

<bullet body>
EOF
)"
```

After the commit completes, show the output of `git log --oneline -1` so the user can confirm the commit landed.

---

## Constraints

- Never run `git commit` before receiving explicit approval in Step 4.
- Never use `git add -A` or `git add .` unless the user said `all` in Step 2B.
- Never use `--no-verify` or any flag that bypasses hooks.
- Never amend an existing commit — always create a new one.
- If `git status` shows the repo is in a rebase, merge, or cherry-pick state, stop and warn the user instead of proceeding.
- Keep the subject line ≤72 characters. If it would be longer, shorten it — do not break this rule.
- Do not add `Co-Authored-By` or any trailer unless the user requests it.
