---
name: brief
description: Use when the user runs /brief or asks to write up what was discussed as a spec or brief. Turns the conversation into a short brief (goal, stories, decisions, test seams, Given/When/Then acceptance tests, out of scope) saved in docs/briefs/. Marks open points instead of guessing; no interview.
disable-model-invocation: true
---

# Write down what was agreed, before anyone builds it

After a long design conversation the decisions live only in the chat. The next session, the
next agent or the reviewer cannot see them, and whoever builds fills the gaps with guesses. This
skill writes the conversation down as a brief: what problem, for whom, what was decided, how it
will be tested, and what is not part of it. It does not run an interview. What the conversation
settled goes in; what it did not settle is marked open, with who has to answer it.

A brief says what to build and why. A blueprint says how the code is shaped, and work orders
split a large brief into pieces. Each reads the brief, so its acceptance tests are the contract.

Arguments: a short name or description of the work (optional: by default the brief covers the
current conversation); `issue` (publish as a GitHub issue instead of a file; only when the user
asks for an issue in so many words).

## Steps

### 1. Collect what is settled
Read the conversation for the problem, who has it, the decisions made and the points left
open. Then read the repo for context the brief must agree with: a glossary (`CONTEXT.md`,
`GLOSSARY.md`, `docs/glossary*`), decision records (`docs/adr/`, `docs/decisions/`), existing
briefs in `docs/briefs/` and blueprints in `docs/blueprints/` for this area. Use the glossary's
words for things. A decision record that forbids what the conversation chose is an open point,
cited by file, never silently followed or silently broken.
If the conversation never states a problem, ask that one question and stop until it is answered:
a brief without a problem is a task list. Do not ask anything else here.
Done when: a list of settled decisions, each traceable to the conversation or a repo file, and a
list of open points.

### 2. Agree the test seams
A seam is the public place where a test can drive the behaviour and see the result: an HTTP
route, a CLI command, a module's exported function, a queue message. Prefer seams the code
already has, the highest one that can show the behaviour, and as few as possible (one is best).
Propose them in one message, each with what a test there catches and what it misses, and ask the
user to confirm or correct. This is the only question the skill asks on its own.
Done when: the user has confirmed the seams, or named different ones.

### 3. Draft the brief
Fill [brief-template.md](references/brief-template.md), in the plain sentences of
[docsmith's rules](../docsmith/references/rules.md). The parts that carry the weight:
- **Goal**: one sentence a reviewer could test.
- **Acceptance tests**: 3 to 10 `Given / When / Then` lines, numbered `AT1`, `AT2`, each naming
  its seam. Every test comes from something the conversation decided; a behaviour nobody decided
  (what the user sees when a payment fails, say) is an `[OPEN: ...]` entry, never a test.
- **Stories**: at most 10. Each says who, what and why in one line.
- **Decisions**: behaviour, interfaces, data shapes and contracts, in words. No file paths or
  line numbers: they change before the brief is done. A short code block is fine only when a
  type, schema or state machine states a decision more exactly than prose.
- **Open questions**: every gap, as `[OPEN: question (who answers)]`. Never filled by a guess.
Done when: a full draft, every section filled or marked "none", every open point listed.

### 4. Check the size
More than 10 stories, more than 8 acceptance tests or more than 3 seams means this is several
pieces of work. Say so, and offer `work-orders` to split it after the brief is saved, rather than
growing the brief. A brief with one acceptance test is fine; it may not need a brief at all, and
the user can say so.
Done when: the size verdict is stated in the message that shows the draft.

### 5. Show it, then save it
Show the draft with the open questions at the top. The user edits, answers open points or says
yes; repeat until yes. Then save it as [where-briefs-live.md](references/where-briefs-live.md)
says: by default a file `docs/briefs/<slug>.md`, never overwriting an existing brief without
asking. Set `status: agreed` in the front matter only when no `[OPEN: ...]` is left; otherwise
`draft`.
Done when: the brief file exists (or the issue is published) and its path or link is shown.

### 6. Hand off
Name the next step that fits: `blueprint` with the brief path when the shape of the code is not
obvious; `work-orders` when step 4 found it too big; `prove-build` to build it test-first
against the acceptance tests. When the work ships, `create-pr brief=<path>` links it and
`review-pr brief=<path>` checks the diff against it.
Done when: the user has the brief path and one suggested next step.

## Never
- Interview the user beyond the problem question (step 1) and the seam check (step 2).
- Turn an undecided point into a requirement, a default or an acceptance test.
- Put file paths, line numbers or working code in the brief (the decision-snippet exception
  aside).
- Publish an issue without the user asking for an issue, without a yes to its text, or to a
  repo the user cannot push to.
- Overwrite or delete an existing brief without a yes.
