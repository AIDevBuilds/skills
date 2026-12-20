# Changelog

One entry per release, per plugin. Newest first. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## dev

### 0.3.0 (2026-12-20)
- `release` rewritten:
  - It reads and bumps every version field the repo has: `plugin.json`, a plugin's marketplace entry, `package.json`, `pyproject.toml` or a `VERSION` file. It refuses when they disagree.
  - `plugin=<name>` releases one plugin in a marketplace repo, with `<name>-vX.Y.Z` tags and commits limited to that plugin.
  - When the default branch blocks direct pushes, it works on a `release/` branch, opens the PR through `create-pr`, and `/release tag` tags the merged commit.
  - It uses existing `[Unreleased]` items as written, never drops a commit silently, flags lines that name companies, people or internal systems, and suggests the bump from the changes.
  - It signs the commit and tag when the repo requires it, never pushes, and prints the push and `gh release create --draft` commands.
- New `scripts/bump_version.py`: dry run by default, prints a diff, edits only the version text (8 tests).

### 0.2.0 (2026-12-20)
- `create-pr` rewritten:
  - It finds and runs the repo's own checks (lint, typecheck, test, build) from its config and CI, never a guessed command.
  - It scans added lines for key-shaped secrets before the preview.
  - It warns about unsigned commits when the target branch requires signatures.
  - It only uses labels the repo already has.
  - The PR body leads with why, then how to verify with real command output, a one-line risk call with rollback, and linked issues.
  - One `yes` now pushes the branch (never force) and opens the PR. PRs open ready for review; `draft=yes` opens a draft.

### 0.1.1 (2026-12-20)
- `smart-commit` now triggers on a plain "commit my changes": its description says to use it instead of running `git commit` directly. Before, it triggered in 0 of 7 test runs; now 3 of 3.

### 0.1.0 (2026-12-20)
- First release: `create-pr`, `release`, `review-pr` and `smart-commit` skills, and the `pr-review-reminder` hook.

## Marketplace

### Unreleased
- Lists `content-pipeline` 0.4.0 from AIDevBuilds/claude-content-pipeline, pinned to commit c88d333.
- CI: pull requests fail when a copied plugin (`writing`, `agent-kit`) differs from what the source repo's publish script produces.

### 0.1.0 (2026-12-20)
- Marketplace created. No plugins listed yet.
