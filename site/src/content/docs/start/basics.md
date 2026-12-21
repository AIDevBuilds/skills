---
title: Skills, hooks and agents in two minutes
description: What the three kinds of thing on this site are, how each one starts, and what it can and cannot do.
sidebar:
  order: 0
---

New to Claude Code plugins? Everything on this site is one of three things.

## Skill

A **skill** is a written procedure Claude follows for one kind of task: steps, checks, templates
and sometimes a small script. Think of it as the checklist a careful senior engineer would use.

- **How it starts:** you type its command (`/dev:brief`), or, for some skills, you ask in plain
  words ("commit this") and Claude picks it up. Each skill page says which.
- **What it can do:** only what Claude can already do in your session. A skill adds discipline,
  not new permissions. Claude Code still asks before running commands you have not allowed.
- **Example:** [smart-commit](/skills/smart-commit/) scans what you staged, splits unrelated
  changes and writes the message in your repo's style.

## Hook

A **hook** is a small program Claude Code runs automatically at a fixed moment, for example
before every shell command. It can block the command or add a note for Claude. You do not call it.

- **How it starts:** always, once the plugin is installed.
- **Example:** [git-safety](/hooks/git-safety/) checks every shell command and blocks a force push
  or a skipped pre-commit hook before it runs.

## Agent

An **agent** is a helper Claude starts for one job, with its own fresh context and a limited set
of tools.

- **Example:** [review-pr](/skills/review-pr/) starts the `review-lens` agent, which can read the
  code and run the tests but has no tools to edit files, so a review can never change your code.

## How they work together

Skills hand files to each other: a [brief](/skills/brief/) becomes
[work orders](/skills/work-orders/), each work order is designed with a
[blueprint](/skills/blueprint/), and the pull request that delivers it is checked against the
same brief. See [how the skills fit together](/start/how-they-fit/).

## Three promises

1. **Nothing outward without a yes.** No push, pull request, comment, issue or tag until you have
   seen exactly what will be sent.
2. **Gaps are marked, not guessed.** What only you can decide is shown as an open question.
3. **Your repo's rules win.** Skills read your checks, conventions and decision records first.
