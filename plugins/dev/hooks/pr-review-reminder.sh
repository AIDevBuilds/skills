#!/usr/bin/env bash
# PostToolUse (Bash): after `gh pr create`, remind Claude to review the new PR before handing it over.
# Branches whose name contains "review-" are exempt (a review's own fix PRs). Needs jq.
input=$(cat)
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty')
printf '%s' "$cmd" | grep -qE '(^|[^[:alnum:]_-])gh[[:space:]]+pr[[:space:]]+create' || exit 0
branch=$(git -C "${CLAUDE_PROJECT_DIR:-.}" branch --show-current 2>/dev/null)
case "$branch" in *review-*) exit 0 ;; esac
jq -n --arg b "$branch" '{hookSpecificOutput: {hookEventName: "PostToolUse", additionalContext: ("A PR was just opened from " + $b + ". Before handing it to the user to merge: run /code-review and /security-review on it, fix each confirmed finding with a test seen failing first, rerun the checks, push, and report what was found and fixed.")}}'
