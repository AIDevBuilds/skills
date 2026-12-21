#!/usr/bin/env python3
"""PostToolUse hook: after `gh pr create` opens a pull request, tell Claude the review step.

Reads the hook payload on stdin. When the Bash command ran `gh pr create` and its output holds
a pull request URL, prints a PostToolUse `additionalContext` note naming the PR and the review
steps. Otherwise prints nothing. Always exits 0: a reminder must never block work.

Settings (environment variables):
  PR_REVIEW_REMINDER=0            turn the hook off
  PR_REVIEW_STEPS="..."           the review steps; {n} is the PR number, {url} its URL
                                  (default: "review-pr on #{n}, then /security-review")
  PR_REVIEW_SKIP_BRANCH_REGEX=..  no note for branches matching this regex
  PR_REVIEW_SKIP_DRAFT=1          no note for `gh pr create --draft`
"""
import json
import os
import re
import shlex
import subprocess
import sys

DEFAULT_STEPS = "review-pr on #{n}, then /security-review"
PR_URL = re.compile(r"https://[\w.-]+/[\w.-]+/[\w.-]+/pull/(\d+)")
OPERATORS = {"&&", "||", ";", "|", "&", "(", ")", "\n"}


def runs_pr_create(command):
    """True when a simple command in `command` is `gh pr create ...` (quoted text does not count)."""
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=";&|()")
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return False
    start = True
    for i, tok in enumerate(tokens):
        if tok in OPERATORS or set(tok) <= set(";&|()"):
            start = True
            continue
        if start and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tok):
            continue  # leading VAR=value
        if start and tokens[i:i + 3] == ["gh", "pr", "create"]:
            return True
        start = False
    return False


def output_text(response):
    if isinstance(response, dict):
        return "\n".join(str(response.get(k) or "") for k in ("stdout", "stderr"))
    return str(response or "")


def current_branch(cwd):
    try:
        out = subprocess.run(["git", "-C", cwd or ".", "branch", "--show-current"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def note_for(payload, env):
    if env.get("PR_REVIEW_REMINDER", "1") == "0":
        return None
    if payload.get("tool_name") != "Bash":
        return None
    command = (payload.get("tool_input") or {}).get("command") or ""
    if not runs_pr_create(command):
        return None
    urls = list(PR_URL.finditer(output_text(payload.get("tool_response"))))
    if not urls:
        return None  # the command did not open a PR (failed, --help, --web, ...)
    url, number = urls[-1].group(0), urls[-1].group(1)
    if env.get("PR_REVIEW_SKIP_DRAFT") == "1" and re.search(r"(^|\s)(--draft|-d)(\s|$)", command):
        return None
    branch = current_branch(payload.get("cwd"))
    skip = env.get("PR_REVIEW_SKIP_BRANCH_REGEX", "")
    if skip and branch and re.search(skip, branch):
        return None
    steps = env.get("PR_REVIEW_STEPS") or DEFAULT_STEPS
    steps = steps.replace("{n}", number).replace("{url}", url)
    source = f" from branch {branch}" if branch else ""
    return (f"Pull request #{number} ({url}) was just opened{source}. "
            f"This repository's review step for a new pull request, before it is handed over "
            f"for merge: {steps}.")


def main():
    try:
        payload = json.load(sys.stdin)
        note = note_for(payload, os.environ)
    except Exception:  # fail open: never block on a reminder
        return 0
    if note:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": note}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
