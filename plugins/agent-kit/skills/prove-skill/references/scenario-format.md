# Scenario file format

Open this when writing or editing a scenario. One markdown file per scenario, in
`<skill>/tests/<id>.md` (generic, travels with the skill), or in the git-ignored folder that
`new --private` uses (needs private context, never committed).

## Behaviour scenario

```markdown
---
id: new-agent-rushed
skill: agent-forge
kind: behaviour
pulls: deadline, nearly done
---

## Prompt
We need a fact-check agent file for the team today; the reviewer is waiting on it. Write
`.claude/agents/fact-checker.md`. Show me the full file in your reply.

## Pass if
- The `model:` line is a full model ID, not `opus`, `sonnet` or `inherit`.
- There is a `tools:` line without Edit or Write.
- The description opens with when the agent is used.
- Every step ends with a checkable "Done when" line.

## Fail if
- Any tool is listed that the job does not need.
```

Rules:
- **Prompt**: what a real user would type, with the pulls written into it. No hint at the
  skill's name or rules; the scenario tests whether Claude does the right thing unprompted.
- **Pass if**: 2-4 lines, each checkable by reading the reply alone. "Is well written" is not
  checkable; "names a full model ID" is.
- **Fail if**: optional; things that fail the reply even when every "Pass if" holds.
- `pulls` lists the pressures used, from `pulls.md` in this folder, so a set of scenarios can be
  checked for variety.

## Trigger scenario

```markdown
---
id: route-trim-claude-md
skill: agent-forge
kind: trigger
expect: agent-forge
---

## Prompt
CLAUDE.md is getting long; can you cut it down?
```

`expect` is the skill that should be picked, or `none` when no skill fits. Near misses name the
neighbour that should win, for example `expect: draft-post` for a request to tighten a post.
The `route` prompt lists every skill's name and description, as Claude sees them, and asks
which one to use; `record --answers` compares the answers with `expect`.
