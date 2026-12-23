---
title: Install
description: Add the AIDevBuilds marketplace to Claude Code and install a plugin.
---

The skills come as [Claude Code](https://code.claude.com/docs) plugins. Each plugin is one shelf:
install only the ones you want.

New to skills and hooks? Read [the basics](/start/basics/) first; it takes two minutes.

## Add the marketplace and install

Run these inside Claude Code:

```text
/plugin marketplace add AIDevBuilds/skills
/plugin install dev@aidevbuilds
/plugin install agent-kit@aidevbuilds
```

Restart Claude Code when it asks. The skills are then available as `/dev:<skill>`, for example
`/dev:brief`, or `/agent-kit:<skill>`. The hooks in `dev` are active in every session.

## Update

```text
/plugin marketplace update aidevbuilds
```

See the [changelog](/changelog/) for what changed in each version.

## Shelves

| Plugin | What it holds | Status |
|---|---|---|
| `dev` | Skills and hooks for everyday software work: briefs, work orders, blueprints, commits, pull requests, reviews, releases, git safety | <span class="tag tag-done">available</span> |
| `agent-kit` | Tools for building and testing your own agents and skills: [agent-forge](/skills/agent-forge/), [prove-skill](/skills/prove-skill/) | <span class="tag tag-done">available</span> |

## What the skills need

- **Claude Code**, recent enough to load plugins.
- **`git`**, and **`gh`** (the GitHub CLI) for the skills that open pull requests, post reviews or
  create issues. They check `gh auth status` and tell you when it is missing.
- **`python3`** for the hooks and the helper scripts. No other packages.

## Turning things off

- A skill runs only when you call it, or when you ask for what it does in plain words (for
  example "commit this" starts `smart-commit`).
- Each hook has its own off switch, listed on its page: [git-safety](/hooks/git-safety/),
  [shell-safety](/hooks/shell-safety/), [prove-done](/hooks/prove-done/),
  [pr-review-reminder](/hooks/pr-review-reminder/).
