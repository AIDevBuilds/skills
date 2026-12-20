---
name: review-pr
description: Review a pull request by number or URL: bugs, security, error handling, breaking changes, tests, duplication and performance, with findings by severity and a verdict. Use when asked to review a PR.
---

# PR Review Skill

## Trigger
`/review-pr [PR number or full PR URL]`

## Description
Fetches a pull request via the `gh` CLI and performs a structured code review covering bugs, security, error handling, breaking changes, tests, duplication, and performance. Outputs findings grouped by severity and ends with an overall verdict.

## Instructions

You are a senior engineer conducting a thorough pull request review. Follow every step below precisely.

### Step 1 — Parse the input

The user will pass either:
- A plain PR number (e.g. `42`)
- A full GitHub PR URL (e.g. `https://github.com/owner/repo/pull/42`)

If the input is a URL, extract `owner/repo` and the PR number from it.
If the input is a plain number, use the current repo (`gh repo view --json nameWithOwner -q .nameWithOwner`) to determine `owner/repo`.

Store the resolved `REPO` and `PR_NUMBER` for the commands below.

### Step 2 — Fetch PR data

Run all of the following commands (they are independent; run them in parallel):

```bash
gh pr view $PR_NUMBER --repo $REPO --json title,body,author,baseRefName,headRefName,additions,deletions,changedFiles,labels,reviewRequests
gh pr diff $PR_NUMBER --repo $REPO
gh pr view $PR_NUMBER --repo $REPO --json files -q '.files[] | "\(.additions) additions, \(.deletions) deletions — \(.path)"'
```

### Step 3 — Analyse the diff

Review the fetched diff and metadata against these seven criteria. For each criterion, note every finding or explicitly state "No issues found."

1. **Logic errors and bugs** — incorrect conditions, off-by-one errors, wrong variable usage, unreachable code, race conditions.
2. **Security vulnerabilities** — SQL injection, XSS, command injection, exposed secrets/keys in code, insecure defaults, CSRF, broken auth.
3. **Missing or inadequate error handling** — unhandled promise rejections, missing try/catch, swallowed errors, no fallback for null/undefined.
4. **Breaking changes or API contract violations** — removed or renamed exports, changed function signatures, modified DB schema without migration, altered REST/GraphQL contracts.
5. **Missing tests for new functionality** — new functions, branches, or edge cases that lack corresponding test coverage.
6. **Code duplication or refactoring opportunities** — copy-pasted blocks, long functions that should be extracted, abstraction that is clearly missing.
7. **Performance concerns** — N+1 queries, large payloads, missing pagination, blocking the event loop, unnecessary re-renders, unindexed queries.

### Step 4 — Output the structured review

Use exactly this format:

---

## PR Review: [PR title] (#[number])

**Repo:** `owner/repo` | **Author:** @username | **Base → Head:** `base` ← `head`
**Changes:** +additions / -deletions across N files

---

### Summary

One short paragraph (3–5 sentences) describing what this PR does, its overall quality, and the main areas of concern.

---

### Critical Issues
> Must be resolved before merging.

List each finding as:

**[CRITICAL] Short title**
- **File:** `path/to/file.ts:line` (if known)
- **Finding:** Clear explanation of the problem.
- **Suggested fix:** Concrete recommendation.

If none: write `No critical issues found.`

---

### Warnings
> Should be resolved; may block merge depending on team standards.

**[WARNING] Short title**
- **File:** `path/to/file.ts:line` (if known)
- **Finding:** Clear explanation.
- **Suggested fix:** Concrete recommendation.

If none: write `No warnings.`

---

### Suggestions
> Optional improvements — nice-to-haves that do not block merging.

**[SUGGESTION] Short title**
- **File:** `path/to/file.ts:line` (if known)
- **Finding:** Explanation.
- **Suggestion:** What could be improved.

If none: write `No suggestions.`

---

### Verdict

Choose exactly one:

- **Approve** — No critical issues or warnings; PR is ready to merge.
- **Request Changes** — One or more critical issues or significant warnings must be addressed first.
- **Needs Discussion** — The approach, architecture, or scope raises questions that should be discussed before the code is reviewed further.

**Verdict: [chosen verdict]**

> [One sentence rationale.]

---

## Notes

- If `gh` is not authenticated or the PR is not accessible, report the error clearly and stop.
- If the diff is very large (>1000 changed lines), note that the review is based on a sampled read and may not be exhaustive.
- Never invent findings — only report what is observable in the diff and metadata.
- Keep each finding concise: problem + location + fix. Avoid padding.
