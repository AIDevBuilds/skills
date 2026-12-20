# Changelog

One entry per release, per plugin. Newest first. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## dev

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
