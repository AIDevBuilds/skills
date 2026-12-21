---
name: shape-first
description: Use when the user runs /shape-first or asks to design a change before coding it. Traces what the change touches, writes a shape sheet (state owners, types, signatures, seams) comparing two real options, agrees it with the user, then builds to it and stops when the shape has to change.
disable-model-invocation: true
---

# Agree the shape of a change before building it

Code written first decides the design by accident: the first place that compiles becomes the
module boundary. This skill makes the shape a decision. It finds what the change touches, puts
two honestly different shapes side by side, lets the user pick, writes the result down, and
then holds the build to it. When the build shows the shape was wrong, the work stops and the
sheet is changed with the user, instead of being patched around in silence.

Arguments: a description of the change, or nothing (ask for one); `deep` (three fresh
subagents each design under one constraint before the shapes are compared; costs three agents).

## Steps

### 1. Restate the goal and check the size
Write the goal in one sentence a reviewer could test. If the change fits in one file and about
30 lines, with no new type, public signature or shared state, say the skill is not needed and do
the change directly. Ambiguity about what "done" means is a question for the user now.
Done when: the user agrees with the one-sentence goal, or the change was routed to a direct edit.

### 2. Trace what it touches
Find every place the change reaches before drawing anything: entry points, the modules that hold
the data involved, every caller of a function whose signature may change (Grep for the name and
read the call sites), tests that pin the current behaviour, and config or schema files. Note
who owns each piece of state today: which module creates it, which may change it.
Done when: a list of touched systems with file paths, and the current owner of each piece of state.

### 3. Draft two shapes
Write shape A and shape B in the format of [shape-sheet.md](references/shape-sheet.md) (give its path to any subagent):
public types and signatures in a code block, the seams and what sits behind each, the owner of
each piece of state, error modes, and what a caller must know. The two must differ in where the
seam goes or who owns the state (for example "extend the existing module" against "a new module
behind an interface"), not only in naming.
With `deep`, run [design-it-twice.md](references/design-it-twice.md) instead of drafting alone,
then reduce the three results to the two strongest, keeping any idea worth grafting.
Done when: two shapes, each complete enough that someone could start coding from it.

### 4. Score and recommend
Score each shape on the four questions in [shape-sheet.md](references/shape-sheet.md#scoring):
one owner per piece of state, one way to do each task, how little callers must know, and how
many existing call sites change. Recommend one, in a sentence, and say what it costs.
Done when: a scoring table and one recommendation.

### 5. Agree and write the sheet
Show both shapes, the table and the recommendation. The user picks, edits or asks for another
option; repeat until they agree. Then write the agreed shape to `docs/design/<slug>.md` (create
the folder if needed; never overwrite an existing sheet without asking), with the rejected shape
and the reason for the choice in its "Decided" section.
Done when: the sheet file exists and the user has said yes to its content.

### 6. Build to the sheet
Implement in small steps, starting with the types and signatures exactly as written, then the
bodies, then the callers. Run the project's tests after each step. Watch for the triggers in
[stop-triggers.md](references/stop-triggers.md). When one fires, stop editing, say what forced
it, propose the change to the sheet, and continue only after the user agrees and the file is
updated. Record each change in the sheet's "Changes during the build" section.
Done when: the change is implemented and the tests pass, with every shape change agreed.

### 7. Check the diff against the sheet
Compare the final diff with the sheet: every public type and signature matches, state has the
listed owner, nothing outside the "Out of scope" list was built, and no seam was crossed in a
way the sheet does not show. Fix a mismatch in code or, with the user's yes, in the sheet. Set
the sheet's status to `built`.
Done when: a short report of matches and fixes, and the sheet status is `built`.

### 8. Hand off
If the agreed work is larger than one session, offer `write-spec` with the sheet path, so the
spec starts from the agreed shape. Otherwise point to `create-pr` and suggest linking the sheet
in the PR body.
Done when: the user has the sheet path and the next step.

## Never
- Write production code before the user agrees the sheet (a throwaway spike to answer a
  question is fine when labelled as one and deleted afterwards).
- Present two shapes that differ only in names, or one shape with a weaker straw alternative.
- Change a public signature, add shared state or add a second workaround without stopping.
- Overwrite or delete an existing design sheet without a yes.
- Claim a subagent is a neutral judge; the fan-out gives options, the user decides.
