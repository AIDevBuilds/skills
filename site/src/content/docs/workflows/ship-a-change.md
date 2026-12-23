---
title: Ship a change safely
description: Staged files to one checked commit, a pull request a reviewer can trust, one review, and a release.
sidebar:
  order: 2
---

**Starts when** work is ready to commit, typed by you or built in the
[idea to code](/workflows/idea-to-code/) workflow.

## The steps

| Step | Skill or hook | Hands over |
|---|---|---|
| 1 | [smart-commit](/skills/smart-commit/) | the staged files, scanned for secrets, as one commit with a message in your repo's style |
| 2 | [create-pr](/skills/create-pr/) | a pull request written for the reviewer: why, what changed, a risk call, the repo's checks run, the brief linked |
| 3 | [pr-review-reminder](/hooks/pr-review-reminder/) | the moment the PR opens, a reminder of the review steps to run before handing it over |
| 4 | [review-pr](/skills/review-pr/) | findings by severity with file:line and evidence, a verdict, one comment posted after your yes |
| 5 | [trust-audit](/skills/trust-audit/), when packages or workflows changed | what the change brings in from outside, and what to fix first. review-pr already runs its two scripts |
| 6 | you | merge |
| 7 | [release](/skills/release/) | the version bumped everywhere, a changelog entry from the commits, a tag |

## Always on

[git-safety](/hooks/git-safety/) checks every shell command Claude runs. Force pushes, discarded
work, skipped hooks, disabled signing and git settings that run hidden programs are stopped
before they run, with the safer way named. [shell-safety](/hooks/shell-safety/) does the same for
secret reads, deletes outside the project and downloaded scripts piped to a shell.

## For agents that run without you

Set `GIT_SAFETY_MODE=strict`. The agent then cannot commit, push or rebase at all: it leaves the
change in the working tree and reports, and a person commits.

## New skills by email

New skills and hooks are announced in the [AIDevBuilds newsletter](https://newsletter.aidevbuilds.com).
