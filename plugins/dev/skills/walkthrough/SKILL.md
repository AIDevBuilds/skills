---
name: walkthrough
description: Use when the user asks how part of a codebase works ("how does login work", "walk me through exports") or where new code should live, or runs /walkthrough. Explains from code it has read, with every line reference checked by a script. Not for a bug's cause, judging a design, or one symbol.
---

# Explain code that was read, with references that hold

An explanation goes wrong in quiet ways: a line number that has moved, a README believed over the
code, a file that looks involved and is never called. This skill reads the real path from its
entry point, checks every reference with a script, and says what it could not settle.

Arguments, after the question: `trace` (also run one existing test and mark the steps seen
running); `report` (also a static HTML page with the flow drawn, in the system temp folder);
`save` (also write `docs/explanations/<slug>.md`, which records the commit it describes).
Only `save` writes in the repository.

Scripts, run from inside the repository: `python3 <this skill's folder>/scripts/explain.py`
(`check`, `render`, `stale`) and `scripts/trace.py`.

## Steps

### 1. Find the way in
When the question could mean two things, say in one line how you read it and go on. List the files
and find where the flow starts: a route, a command, a job, an exported function. If
`docs/explanations/` has a page on this, run `explain.py stale <page>`: a current page is your
starting point, a stale one names the files to read again.
Done when: the entry point is named, or for "where should this live", the nearest existing thing of
the same kind.

### 2. Read the path
Follow the calls from the entry point to the end, opening every file on the way. Check who calls a
file before calling it part of the flow. Compare what docs and comments claim with the code; the
code wins, and the difference is worth telling.
- Up to about thirty files: read them yourself, several in one call.
- More than that, or when the user asks to split the reading: start two to four `Explore` subagents in one message, each with one angle and the
  instructions in [explore.md](references/explore.md). Where two of them disagree, open the code.
Done when: every step from entry to end has a line you have read behind it.

### 3. Trace (only with `trace`)
Pick the smallest existing test that goes through the flow and run
`trace.py -- <command for that one test>`. If no test covers it, say so and go on without; write no
test. Never trace a command that deploys, migrates, or reaches a real service.
Done when: the called functions are listed, or the reason there is no trace is stated.

### 4. Write and check
With no argument, write the chat answer in the shape in [shape.md](references/shape.md), then pass
all its references to one `explain.py check 'path:line=text on that line' ...` and correct what it
reports before showing it.
With an argument, write the JSON described in the same file to the system temp folder and run
`explain.py render <file>`, with `--trace <trace file>`, `--html` or `--save <slug>` as asked. It
corrects lines that moved and refuses to write when a reference is wrong.
Done when: the script says every reference is right.

### 5. Show it
Start with the answer itself, with no line on how it was made; end with the paths of any files
written.
When the code looks hard to change, say so in one sentence and name `/restructure`, which
measures that. When a gotcha looks like a real bug, name it and offer `root-cause`; change nothing.
Done when: the user can open the first file and follow the flow from there.

## Never
- Cite a line you have not read, or show an answer before its references are checked.
- Run the project's code without `trace`; a snippet that calls it counts. Say "from reading" and
  offer `trace` when a point needs a run to settle.
- Present a guess as fact: what the code does not settle goes under "not settled".
- Open files that hold credentials; name the variable the code reads, not its value.
- Edit code, or overwrite a saved page without a yes (`--replace`).
