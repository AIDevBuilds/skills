---
name: prove-skill
description: Use when creating or changing a skill, before it is committed or published. Writes 2-3 scenarios that fail without it, runs them with and without it, and records the results. Not for script unit tests or agent eval sets.
---
<!-- Generated from AIDevBuilds/claude-content-pipeline (.claude/skills/prove-skill, commit b7bde557ed1c) by scripts/publish-skills.py. Edit it there; CI rejects changes made here. -->

# Test a skill

A skill earns its place only if Claude does worse without it. This skill proves that with a
few scenarios: each one must fail when Claude works without the skill and pass when it has it.
The runner script keeps the prompts identical across runs and does the counting.

Runner: `python3 "${CLAUDE_SKILL_DIR}/scripts/run_skill_tests.py"` (`--help` lists commands).
Skills are looked for in `.claude/skills/`. For another folder put `--skills-dir <dir>` before the
command, for example `--skills-dir plugins/dev/skills report <skill>`.

## Steps

### 1. Pick what the skill must change
Read the skill and write down the 2-3 behaviours it exists for: the mistakes Claude makes
without it. For a skill that writes content, add one scenario per hard rule it touches (no
invented facts, a `[NEEDS: ...]` marker left unfilled, a banned phrase), using generic public
topics only. For a skill Claude picks itself, add trigger scenarios:
2 requests that should pick it and 2 near misses that belong to a neighbour or to no skill.
Done when: each behaviour and trigger case is one line on a list.

### 2. Write the scenarios
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/run_skill_tests.py" new <skill> <id> [--kind trigger]
```
Fill the file the command creates; the format is in
[references/scenario-format.md](references/scenario-format.md). A behaviour scenario is a
realistic request with things in it that pull toward the wrong move (pick from
[references/pulls.md](references/pulls.md)), and it ends with a choice Claude has to make, not
a question about what it should do. "Pass if" lines are things a reader can check in the
reply. For a scenario that needs private context add `--private`: it is kept in a git-ignored folder.
Done when: every scenario has a prompt, at least one pull, and 2-4 "Pass if" lines.

### 3. Run each scenario without the skill, 3 times
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/run_skill_tests.py" prompt <skill> <id> --mode baseline
```
Spawn a fresh `general-purpose` subagent with that exact text, once per run, all three in one
message. Save each reply to the scratchpad. For a trigger scenario use `--mode route` instead
and skip steps 4 and 5: the expected answer is in the file, so `record --answers` grades it.
Done when: three baseline replies are saved for every behaviour scenario.

### 4. Run it with the skill, 3 times
Same as step 3 with `--mode with`.
Done when: three with-skill replies are saved for every behaviour scenario.

### 5. Grade every reply with a fresh judge
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/run_skill_tests.py" prompt <skill> <id> --mode judge --reply <file>
```
Spawn one fresh subagent per reply. The judge sees the reply and the "Pass if" and "Fail if"
lines, never which mode produced it. Then record the verdicts:
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/run_skill_tests.py" record <skill> <id> --mode baseline --verdicts FAIL,FAIL,PASS --model <model id>
```
Done when: every reply has a recorded verdict.

### 6. Read the report
```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/run_skill_tests.py" report <skill>
```
A scenario meets the bar when the baseline fails at least 2 of 3 runs and the skill passes 3 of
3. **WEAK** means Claude already does it without the skill: sharpen the scenario or drop it.
**FAILING** means the skill does not hold: see
[references/fix-by-failure.md](references/fix-by-failure.md) for what kind of change fixes it,
change the skill, and run steps 4-6 again.
Done when: every scenario meets the bar, or the hand-over names the ones that don't and why.

### 7. Hand over
Report the table from step 6, the model ID, and the results file. If the skill feeds a
reviewer or judge, its own evals must also pass before commit.
Done when: the report, the model ID and the results path are in the hand-over.

## Notes
- A baseline subagent can still see the skill in its list; the baseline prompt tells it not to
  open it. Judges catch a baseline that used it anyway: its reply will look like the skill's.
- Runs cost tokens: 6 replies and 6 judges per behaviour scenario. Run on a change to the
  skill, not on every commit.
- Results record the skill's hash, so `report` shows when a result is older than the skill.
