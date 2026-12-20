---
name: release
description: Cut a release: bumps the version (semver), writes the changelog entry from commits since the last tag, and commits and tags only after you approve. Never pushes. Use when asked to release, bump the version or tag a release.
---

# Release Skill

## Trigger
`/release [major|minor|patch]`

## Description
Bumps the project version using semver, generates a categorized changelog entry from
commits since the last tag, asks for confirmation, then commits and tags the release.
Never pushes — only the user pushes.

## Usage

```
/release patch  → 1.0.0 to 1.0.1  (bug fixes)
/release minor  → 1.0.0 to 1.1.0  (new features)
/release major  → 1.0.0 to 2.0.0  (breaking changes)
```

---

## Instructions

Follow every step in order. Do not modify any file until the user confirms in Step 5.

---

### Step 1 — Validate Input & Branch Safety

**1a — Argument check:**

Parse the raw argument. Accept exactly one of: `major`, `minor`, `patch` (case-insensitive).

If the argument is missing or not one of those three values, stop immediately and show:

```
Usage:
  /release patch  → 1.0.0 to 1.0.1  (bug fixes)
  /release minor  → 1.0.0 to 1.1.0  (new features)
  /release major  → 1.0.0 to 2.0.0  (breaking changes)
```

Do not proceed further.

**1b — Branch check:**

```bash
git branch --show-current
```

If the current branch is NOT `main` or `master`, stop and tell the user:

```
❌ You are on branch [branch-name].
   Releases must be made from main.
   Please merge your PR first, then:
     git checkout main && git pull
   Then run /release again.
```

Do not proceed further.

**1c — Dirty working tree check:**

```bash
git status --short
```

If the output is not empty, warn the user:

```
⚠️ You have uncommitted changes:
   [list the files]
   Do you want to continue anyway? (yes/no)
```

Wait for the user's answer. If `no`: stop. If `yes`: continue.

Only proceed to Step 2 when all three validations pass.

---

### Step 2 — Read Current Version

Find the version file the repo already uses, in this order: `package.json` (`"version"`), `pyproject.toml` (`[project] version`), `.claude-plugin/plugin.json` (`"version"`), `Cargo.toml`, or a top-level `VERSION` file. If there are several, ask which one is the source of truth. If there is none, stop and ask.

Show the user:

```
Current version: X.X.X
```

---

### Step 3 — Calculate New Version

Apply the semver bump:

| Argument | Rule | Example |
|---|---|---|
| `patch` | Increment last number | 1.2.3 → 1.2.4 |
| `minor` | Increment middle, reset patch to 0 | 1.2.3 → 1.3.0 |
| `major` | Increment first, reset minor + patch to 0 | 1.2.3 → 2.0.0 |

Store the new version as `NEW_VERSION`.

**Tag collision check:**

```bash
git tag -l "vNEW_VERSION"
```

If the tag already exists, stop and tell the user:

```
❌ Tag vNEW_VERSION already exists.
   Did you mean to bump to a different version?
```

Do not proceed further.

Show the user:

```
New version will be: NEW_VERSION
```

---

### Step 4 — Collect & Categorize Commits

**4a — Fetch commits since last tag:**

```bash
git describe --tags --abbrev=0 2>/dev/null
```

- If a previous tag exists (`LAST_TAG`):
  ```bash
  git log LAST_TAG..HEAD --oneline --no-merges
  ```
- If no previous tag exists:
  ```bash
  git log --oneline --no-merges -20
  ```

**4b — Filter skip commits:**

Before classifying, silently drop any commit whose message contains any of these (case-insensitive):

`merge`, `changelog`, `release`, `version bump`, `wip`, `chore: release`, `temp`, `asdf`, `misc`

**4c — Classify each remaining commit using this exact decision tree (in order):**

1. Starts with `feat:` or `feat(` → **Added**
2. Starts with `fix:` or `fix(` → **Fixed**
3. Starts with `refactor:`, `perf:`, `chore:`, `docs:`, `build:`, `ci:` (or scope variants) → **Changed**
4. Message contains `remove`, `delete`, `deprecate`, or `drop` (anywhere, case-insensitive) → **Removed**
5. Cannot match above — try keyword auto-classification:
   - Contains `add`, `implement`, `create`, `new`, `support`, `introduce`, `enable`, `allow`, `build` → **Added** + mark 🤖
   - Contains `fix`, `resolve`, `correct`, `handle`, `prevent`, `stop`, `broken`, `wrong`, `not working`, `issue`, `bug`, `patch`, `repair`, `recover` → **Fixed** + mark 🤖
   - Contains `update`, `improve`, `refactor`, `clean`, `optimize`, `restructure`, `rename`, `move`, `replace`, `upgrade`, `migrate`, `tweak`, `adjust`, `rework` → **Changed** + mark 🤖
   - Contains `remove`, `delete`, `drop`, `cleanup`, `kill`, `retire`, `eliminate`, `purge` → **Removed** + mark 🤖
6. Truly unclassifiable (single words, gibberish, too vague) → **⚠️ Uncategorized** (never silently drop)

**4d — Format each commit message:**

- Strip the conventional prefix and scope: `feat(auth): add login` → `Add login`
- Capitalize the first letter
- No trailing period
- Keep the short hash available for reference

---

### Step 5 — Preview & Confirm

Show the full preview in Keep a Changelog format:

```
─────────────────────────────────────────
  RELEASE PREVIEW: vNEW_VERSION
─────────────────────────────────────────
## [NEW_VERSION] - YYYY-MM-DD

### Added
- Add notification bell with unread count badge
- Implement dark mode support 🤖

### Fixed
- JWT not refreshing on mobile

### Changed
- Update button component styles 🤖
- Improve UserService async patterns

### Removed
- Remove deprecated legacyGetUser function

─────────────────────────────────────────
🤖 Auto-classified (please verify):
  "Implement dark mode support" → Added
  "Update button component styles" → Changed

⚠️ Uncategorized — needs your input (N commits):
  - "wip stuff" (abc1234)
─────────────────────────────────────────
```

Rules:
- Only show sections that have at least one entry — omit empty sections entirely
- 🤖 marker appears inline next to the commit line in the preview
- The 🤖 auto-classified block only appears if there are auto-classified commits
- The ⚠️ uncategorized block only appears if there are unclassified commits

**If there are ⚠️ Uncategorized commits:**

Do NOT proceed to Step 6. Ask about each one individually:

```
Where should '[commit message]' (hash) go?
  1. Added
  2. Fixed
  3. Changed
  4. Removed
  5. Skip (exclude from changelog)
```

Wait for the user's answer for each commit. After all are resolved, show the updated final preview and ask again for confirmation.

**If all commits are classified:**

Ask:

```
Proceed with release? (yes/no)
```

Stop and wait. Do not touch any file until the user says `yes`.

---

### Step 6 — Apply Changes (only after user confirms yes)

Run all sub-steps in order. If any sub-step fails, stop immediately, report exactly what succeeded and what failed, and give recovery instructions.

**6a — Bump the version in the version file found in Step 2:**

For `package.json`, run `npm version NEW_BUMP_TYPE --no-git-tag-version` (it also updates `package-lock.json`). For any other file, edit only the version value.

Verify the file now holds `NEW_VERSION`. If it does not match, stop and report.

**6b — Update CHANGELOG.md:**

Read the existing `CHANGELOG.md`. If it does not exist, create it with this header:

```markdown
# Changelog

All notable changes to this project will be documented here.
```

Prepend the new entry directly below the header block, above all existing `## [...]` entries.
Use today's date in `YYYY-MM-DD` format.
Only include sections (`### Added`, `### Fixed`, etc.) that have at least one entry.
**Remove all 🤖 markers** — they were for the preview only and must not appear in the file.
Never delete or modify any existing entries.

The resulting structure:

```markdown
# Changelog

All notable changes to this project will be documented here.

## [NEW_VERSION] - YYYY-MM-DD

### Added
- Add notification bell with unread count badge

### Fixed
- JWT not refreshing on mobile

## [PREVIOUS_VERSION] - PREVIOUS_DATE

...existing entries untouched...
```

**6c — Stage changes:**

```bash
git add <version file(s)> CHANGELOG.md
```

**6d — Show staged diff for user confirmation:**

```bash
git diff --cached --stat
```

Show the output to the user.

**6e — Create release commit:**

```bash
git commit -m "chore: release vNEW_VERSION"
```

**6f — Create git tag:**

```bash
git tag -a vNEW_VERSION -m "vNEW_VERSION"
```

If the repo requires signed commits or tags (a ruleset, or `tag.gpgSign` set), git signs with the configured key; never pass a flag that turns signing off.

---

### Step 7 — Final Summary

Show:

```
─────────────────────────────────────────
✅ Branch: main
✅ Version bumped: OLD_VERSION → NEW_VERSION
✅ CHANGELOG.md updated:
   - X entries in Added
   - X entries in Fixed
   - X entries in Changed
   - X entries in Removed
✅ Committed: chore: release vNEW_VERSION
✅ Tagged: vNEW_VERSION

To publish this release, run:
  git push && git push --tags
─────────────────────────────────────────
```

Do NOT push. Do NOT suggest running `git push` automatically. Only show the command for the user to run manually.

---

## Absolute Safety Rules (never break these)

- NEVER run on any branch other than `main` or `master`
- NEVER skip Step 5 confirmation — no file is touched before `yes`
- NEVER push to remote — only the user pushes manually
- NEVER modify any file other than the version file(s) found in Step 2 and `CHANGELOG.md`
- NEVER overwrite or delete existing `CHANGELOG.md` entries
- NEVER create a tag that already exists
- NEVER silently drop a commit — every commit must be classified, auto-classified, or escalated to the user
- NEVER include 🤖 markers in the final `CHANGELOG.md`
- If anything fails mid-way: stop immediately and report exactly what succeeded, what failed, and how to recover
