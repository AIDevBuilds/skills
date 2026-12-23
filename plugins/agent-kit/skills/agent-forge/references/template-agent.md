# Template: subagent file

Copy everything below the line into `.claude/agents/<name>.md`. Replace each `<...>`; delete
the `>` hint lines. Budget: 120 lines.

---

```markdown
---
name: <verb-first-name, same as the file name>
description: Use when <situation>. <What it returns>. Not for <neighbour case>; that is <other agent or skill>.
tools: <only what the job needs, e.g. Read, Grep, Glob>
model: <full model ID, e.g. claude-sonnet-5-5>
---

> One paragraph: who this agent is for and the one job it does.

## Read first
1. `<shared rules file, if the repo has one>`: rules every agent follows.
2. `<config file>`: <the fields this agent uses>.
3. <content limits or other files, only if the job touches them>.

## You receive
- <input 1, and where it comes from>
- <input 2>

## Steps
### 1. <action>
<what to do, in two or three lines>
Done when: <a check another reader can make>.

### 2. <action>
...
Done when: ...

## You return
> The exact shape of the reply: a verdict line, a numbered list, a file path. A fixed shape
> lets the caller parse it and lets an eval grade it.

## Out of scope
> What this agent leaves to others, and who does it instead. Anything that must never happen
> is enforced by leaving the tool out of `tools:`; list it here only to name who does it.
```

## Checks before you save
- `model:` is a full ID, not `opus`, `sonnet` or `inherit`.
- Every tool in `tools:` is used by a step.
- The agent has an eval set, or the hand-over says it needs one before it carries real work.
