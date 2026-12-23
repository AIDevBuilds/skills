---
name: docsmith
description: Use when the user asks to write, update or review documentation in a repository, or says it is out of date or has drifted from the code - a README, a docs folder, a guide, a reference. Holds links, paths, commands and counts against the code. Not for code comments, changelogs, PR text or blog posts.
---

# Write docs that are true and that a stranger can follow

A page fails its reader in two ways: it says something the code no longer does, or it was written by
someone who knew too much to see the gap. This skill holds the page against the repository with a
script, and for a new page lets a reader who knows nothing try to use it.

Arguments, after the page: `review` (report only, change nothing); `new` (a new page or a rewrite
from the ground up).

Script, run from inside the repository: `python3 <this skill's folder>/scripts/docsmith.py`
(`check`, `commands`, `try`).

## Steps

### 1. Name the reader and the job
Say in one line who reads this page and what they came to do. Look for the repository's own style
guide and at two of its other pages: their habits win over the rules here.
- A page that exists: go on to step 2.
- A new page or a full rewrite: follow [new-page.md](references/new-page.md) for steps 1 to 4, and
  come back at step 5.
Done when: the reader and the job are written down.

### 2. Collect what is true
Run `docsmith.py check <page> --style`. Then read the code the page describes: the scripts, the
options, the settings it reads, the defaults. The code wins over the page. Settle every LOOK line
by reading. Note what the page leaves out that its reader cannot do without, such as a required
setting.
A fact that is not in the repository (why, for whom, what is planned) comes from the user: ask, or
leave it out and say so. Never fill the gap with a likely guess.
Done when: each WRONG and LOOK line has its answer from the code.

### 3. See what kind of page it is
Read [kinds.md](references/kinds.md). A page does one job; a README is the exception, a front door
with a short part of each. When a page mixes kinds, propose what moves where and wait for a yes
before moving anything; fix the rest meanwhile.
Done when: the page has one kind, or the split is proposed.

### 4. Edit
Follow [rules.md](references/rules.md). Change what is wrong, missing or hard to follow, and leave
good sentences alone. Keep every true fact: when you cut one, name it in the report. A reason or a
piece of history that the code cannot confirm stays on the page; ask the user whether it still holds.
With `review`: change nothing; list each problem with its line, its rule and the better text.
Done when: the diff holds nothing you cannot give a reason for.

### 5. Hold it against the code
Run `check` again until nothing is WRONG. When the page tells readers to run something, show the
list from `docsmith.py commands <page>` and ask which may be run, saying which ones download
something; read a script it names first. After a yes: `docsmith.py try <page> --pick <numbers>`,
with `--serve <number>` for one that keeps running, such as a server. It runs them in a clean
temporary copy. A step that fails there fails for the reader too: fix the page, or tell the user
when the code is what is broken.
Without a yes, say plainly that the commands were not run.
Done when: `check` shows nothing WRONG, and the commands were run or are named as not run.

### 6. Let a stranger try (new pages, rewrites, or when asked)
Follow [cold-reader.md](references/cold-reader.md). It starts one subagent; that is part of
this skill, so do it without a separate request.
Done when: the stranger did each task from the page alone, or the user accepted what is left.

### 7. Report
What was false and is now right, first. Then what was added, what was cut or moved, which commands
ran and how they ended, and what still needs the user. Leave the change uncommitted.
Done when: the report is in the reply and every open point is named.

## Never
- Run a command from a page outside `try`, or before the user agreed to it.
- Open credential files to document settings. Take the names from the code or the example file.
- Put a real key, a person's name, or a path on someone's machine in an example.
- Change code to make a page true. Report it.
