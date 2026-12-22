---
name: restructure
description: Use when the user runs /restructure to find where a codebase is hard to change. Measures which files change together and who imports them, ranks a few module changes in a report outside the repo, then takes the one the user picks to blueprint. Changes no code.
disable-model-invocation: true
---

# Find the module worth reshaping, with evidence

Asked to improve an architecture, it is easy to produce a list of tidy ideas nobody needed. This
skill starts from where the code has actually been hard to change: files that keep changing
together, and callers that all have to know the same thing. It ranks a few candidates with
numbers a script measured, lets the user pick one, and hands that one to `blueprint`.

Words used here. A module's **surface** is all that its callers have to know about it: names,
order of calls, errors, settings. A **deep** module does a lot behind a small surface; a
**thin** one has a surface about as large as its code. A **seam** is a place where what sits
behind can change without its callers changing.

Arguments: nothing (the whole repository); a folder or an area in words ("the billing code");
`days=<n>` (history to measure, 180 by default); `pick=<n>` (continue from a report already made);
`report` (write the report even for a small area, for example to share with a manager).

Scripts, run from inside the repository: `python3 <this skill's folder>/scripts/survey.py`
(`hotspots`, `evidence`) and `scripts/report.py`. Both only read the repository.

## Steps

### 1. Scope and past decisions
Take the area the user named, else the whole repository. Read the decisions already recorded,
if there are any (`docs/adr/`, `docs/decisions/`, `docs/blueprints/`, architecture notes in
README or CLAUDE.md), and note what each one rules out.
Done when: the scope is stated in one line and the recorded decisions are listed, or "none found".

### 2. Measure
Run `survey.py hotspots`, with `--path <folder>` for a named area. It gives the files changed
most often, the groups that change together, and thin files. A short or squashed history makes
these numbers weak: say so and rely more on the callers.
Done when: the clusters worth reading are listed, each with the number that put it there.

### 3. Read the clusters
Read each cluster, its callers and its tests with the questions in
[candidates.md](references/candidates.md). When `small` is false, give this to one fresh
read-only subagent (`Explore`) with the scope, the survey output, the recorded decisions and the
path of that file. Files that change together for a good reason (a feature and its docs, a type
and its one user) are not a candidate.
Done when: each cluster is a candidate with quoted code behind it, or set aside with a reason.

### 4. Rank
Keep at most five candidates. Write them as JSON in the shape given in
[candidates.md](references/candidates.md), to a file in the system temp folder. Add the one-page
summary for decision makers, written as [summary.md](references/summary.md) says, for the
candidate you will recommend, and run `report.py <file>`. The script measures the evidence for
each one, orders them, and lowers a "strong" candidate its numbers do not support. For a small
repository, unless the user asked for the report, run `survey.py evidence <files>` for each of
one to three candidates instead and give them in the chat. No candidate that holds up is a valid result: say so and stop.
A candidate that goes against a recorded decision is kept only when its evidence is strong, and
names the decision.
Done when: every candidate shown has measured numbers.

### 5. Show and ask
Show the ranked candidates, two or three lines each, with the paths of `report.md` and
`report.html`; say that its first page is for people who do not read code. Recommend one and say
why now. Ask which to take on. Propose no signatures yet.
Done when: the user has picked one, or has said none.

### 6. Settle what the design needs
For the picked candidate, ask only what the code does not answer, in one message, following
[handover.md](references/handover.md): what must stay the same for callers, what is about to
change in this area, and what each outside dependency behind the new surface is. List the tests
that would be replaced and get a yes to that list; none is deleted here.
Done when: the constraints, the kind of each dependency and the test list are agreed.

### 7. Hand to blueprint
Show the hand-over in the format in [handover.md](references/handover.md), then say to run
`/blueprint` next, in this conversation, so that it picks the text up. blueprint ships in the same
plugin and only the user can start it, so it is not in your list of skills; do not report it as
missing. It compares two shapes, writes the file and holds the build to it. Stop here.
Done when: the user has the hand-over text and the next command.

## Never
- Change code, delete a test, or write a file inside the repository.
- Give a number that no script printed, or call a candidate strong when the report lowered it.
- Estimate time or money, or state how many customers are affected; name who could answer.
- Suggest a change only for tidiness: no commit, caller or bug that shows the cost, no candidate.
- Write or propose a decision record; recorded decisions are read, not edited.
- Design the interface here, or start `blueprint` without the user's word.
