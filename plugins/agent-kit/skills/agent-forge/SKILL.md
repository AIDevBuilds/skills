---
name: agent-forge
description: Use when writing, reviewing or trimming a subagent file, a SKILL.md or a CLAUDE.md. Fills the house template, checks the trigger line and size budget with a lint, and lists every rule that has no enforcer yet.
---
<!-- Generated from AIDevBuilds/claude-content-pipeline (.claude/skills/agent-forge, commit b7bde557ed1c) by scripts/publish-skills.py. Edit it there; CI rejects changes made here. -->

# Write an agent or skill file

Claude reads these files on every run. A line that adds nothing still costs context, and a
vague line sends the run the wrong way. This skill writes them to one standard and checks
the result with a script.

## Steps

### 1. Name the kind and the job
Pick one: **subagent** (`.claude/agents/<name>.md`), **skill Claude picks itself** (from its
description), **skill the user runs** (`disable-model-invocation: true`, started as `/name`),
or **always-loaded file** (`CLAUDE.md`). Then write the file's single job in one sentence.
Done when: the kind is chosen and the job fits in one sentence without "and".

### 2. Start from the template
Copy [references/template-agent.md](references/template-agent.md) or
[references/template-skill.md](references/template-skill.md) and fill every section. For a
subagent:
- `model:` is a full model ID such as `claude-sonnet-5-5`. An alias (`opus`) or `inherit`
  lets a new default model change the agent without anyone deciding it.
- `tools:` lists only what the job needs. When the agent must never do something, take the
  tool away instead of writing a sentence about it: a reviewer that must not edit gets no
  Edit or Write.
- The first section says what to read before working: the repo's shared rules file if it has
  one, then config and any content limits.
Done when: every section is filled and no template hint is left in the file.

### 3. Write the description
The description is the only text Claude sees when it decides whether to use the file, so it
is written for that decision. Rules in [references/trigger-rules.md](references/trigger-rules.md).
Done when: someone reading only the description can say when the file applies and when a
neighbouring skill applies instead.

### 4. Write the steps
One action per step. End each with a `Done when:` line that a second reader can verify: a
file exists, a command exits 0, a count is zero, a choice is written down. State what to do;
keep a "never" only for a hard rule, and say what to do instead next to it.
Done when: every step ends in a `Done when:` line.

### 5. Move detail out
Anything only some runs need (a long rubric, platform specifics, worked examples) goes to
`references/<topic>.md`, linked from the step that needs it with one line saying when to open
it. References link back to nothing deeper. A reference over 100 lines opens with a contents
list. A rule that another file already owns is linked, not repeated.
Done when: the file is within budget (skill 150 lines, agent 120 lines), or the reason for
going over is written in the hand-over.

### 6. Run the lint
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/lint_agent_files.py" --strict <file>
```
With no file it checks every agent and skill in `.claude/` and `plugins/*/`. Without `--strict`, budget and style
findings are warnings; new files are held to `--strict`.
Done when: the lint exits 0 with `--strict` for a new file, or reports no errors for an
existing one.

### 7. Name an enforcer for every rule
Go through each line that says always, never, must or only, and write next to it what makes
it true: a missing tool, a hook, a script check, an eval, or nothing but the prompt. A
prompt-only rule that code could check goes on the list to harden next (the repo's guard
table, if it keeps one).
Done when: each rule line has an enforcer, and the prompt-only ones are listed.

### 8. Hand over
Report the file, its line count against the budget, the lint result, the prompt-only rules,
and the tests it still needs (the `prove-skill` skill writes them, if it is installed). A changed agent file needs
a fresh eval run before commit wherever the repo requires one.
Done when: all five are in the hand-over.

## Trimming an existing file
Run the same steps over what is already there. Sort each block into one of three: it repeats
what code or config already says (delete it), a script could check it (add the check, then
delete the sentence), or it needs judgement (keep it and tighten it). Policy and security
rules stay until code enforces them. Trimming a reviewer's prompt can change its verdicts, so
rerun its evals before calling the trim done.
