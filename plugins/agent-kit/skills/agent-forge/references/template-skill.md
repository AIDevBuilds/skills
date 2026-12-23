# Template: skill folder

Copy the block below into `.claude/skills/<name>/SKILL.md`. Replace each `<...>`; delete the
`>` hint lines. Budget: 150 lines for SKILL.md.

---

```markdown
---
name: <verb-first-name, same as the folder>
description: Use when <situation>. <What it produces>. Not for <neighbour case>; that is <other skill>.
---
> For a skill only the user starts, add `disable-model-invocation: true` to the frontmatter.

# <Title>

> Two or three lines: why this skill exists and what goes wrong without it.

## Read first
> Config fields, content limits, the shared rules file. Only what this skill uses.

## Steps
### 1. <action>
<what to do>
Done when: <a check another reader can make>.

### 2. <action>
...
Done when: ...

## References
- [references/<topic>.md](references/<topic>.md): open when <situation>.
```

## Folder layout
```
<name>/
  SKILL.md      steps and pointers, within budget
  references/   detail some runs need, one level deep, linked from SKILL.md
  scripts/      code the steps run; tests next to it as test_<script>.py
  assets/       fonts, icons, templates the output uses
  examples/     generic samples, never real content
```
The folder must work when copied on its own into another project: no path outside it is
required, and scripts write their output outside the skill folder.
