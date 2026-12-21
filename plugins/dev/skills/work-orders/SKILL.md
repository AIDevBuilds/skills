---
name: work-orders
description: Use when the user runs /work-orders or asks to split a brief, blueprint or plan into tickets. Drafts small end-to-end work orders with dependencies, files and the brief's acceptance tests, checks coverage, cycles and file clashes by script, agrees the split, saves to docs/work-orders/.
disable-model-invocation: true
---

# Split work into orders that each ship on their own

A large change built in one go is hard to review and hard to stop halfway. Split it by layer
(database, then API, then UI) and nothing works until the last piece lands. This skill splits
it into thin end-to-end work orders instead: each makes one behaviour work through every
layer, can be checked on its own, and names the orders it waits for. A script checks the split
before you see it: every acceptance test of the brief belongs to exactly one order, there are no
circular dependencies, and two orders that edit the same files have an order between them.

Arguments: a brief, blueprint or issue (`docs/briefs/<slug>.md`, `#12`), or nothing (use the
brief named in the conversation, else the conversation itself); `dry-run` (show the split, save
nothing); `issue` (publish as GitHub issues; only when the user asks for issues in so many words).

## Steps

### 1. Load what is being split
Read the brief in full, with its acceptance tests (`AT1`, `AT2`, ...), decisions, seams and out
of scope, and the blueprint it links. An issue is read with `gh issue view <n> --comments`. With
no brief, say that `brief` would give the split a contract to check against and offer it; if the
user goes on without one, each order carries its own acceptance criteria and step 5 runs without
`--brief`. A brief whose `status` is `draft` has open points: list them and ask whether to split
anyway, marking the orders that depend on an answer.
Done when: the acceptance tests (or the user's decision to go without) and the open points are listed.

### 2. Explore the code
Find what the work touches: entry points, the modules behind each seam, the tests that cover
them. Note the files each behaviour will create or change, as globs (`src/export/**`). Look for
a prefactor: a change to existing code, behaviour unchanged, after which the new behaviour is a
small addition instead of a struggle. It becomes the first order.
Done when: a file list per behaviour, and any prefactor named.

### 3. Draft the orders
Write each order in [work-order-template.md](references/work-order-template.md) into a scratch
folder outside the repo (`mktemp -d`), numbered from `01` with blockers first. Rules:
- **Vertical**: an order makes one behaviour work end to end, through every layer it needs, and
  is verifiable when it lands. "Database tables for reports" is not an order; "export one sales
  report as CSV" is.
- **Small**: at most about 3 seams, about 10 files and 1 to 4 acceptance tests. Split anything
  bigger. No effort estimates: the size limit does that job.
- **Owned tests**: each of the brief's acceptance tests goes to exactly one order, quoted
  word for word with its id.
- **Real dependencies only**: an order depends on another only if it cannot start or cannot pass
  without it.
- **Wide refactors** (one mechanical change across many files, such as a rename) cannot be
  sliced vertically; sequence them as [wide-refactor.md](references/wide-refactor.md) says.
Done when: one file per order in the scratch folder, each with `files`, `depends_on` and `verify`.

### 4. Check the split
Run `python3 scripts/order_graph.py <scratch folder> --brief <brief path> --write-index` (from
this skill's folder). Fix every ERROR before going on: an uncovered acceptance test, an unknown
or circular dependency, a missing `files` or `verify`. For each WARNING about shared files, add
the dependency that orders them or split the files differently; a warning left in place is
shown to the user with the reason.
Done when: the script exits 0, and every warning is fixed or explained.

### 5. Agree the split
Show a table (number, title, kind, depends on, acceptance tests, files), the coverage table from
`index.md`, what can start now, what can run at the same time without touching the same files,
and the longest chain. Ask: is the size right (too coarse, too fine)? Is each dependency real?
Should any orders be merged or split? Change, re-run step 4, and show again until the user says yes.
With `dry-run`, stop here.
Done when: the user has said yes to the split.

### 6. Save
Save into `docs/work-orders/<feature>/` (the feature slug matches the brief's): if that folder
exists, show what differs and ask before replacing anything; else `mkdir -p` it and copy the
files, not the folder: `cp <scratch>/*.md docs/work-orders/<feature>/`. Re-run step 4's command on
the saved folder, and check no order file landed anywhere else under `docs/`. Add
`links.work_orders: docs/work-orders/<feature>/` to the brief's front matter only after asking.
For GitHub issues, save the folder too, then follow [publish-issues.md](references/publish-issues.md);
it has the checks that must pass first.
Done when: the folder (or the issues) exist and their paths or links are shown.

### 7. Hand off
Name the first order to build, from "can start now". Each order is built on its own branch:
with `prove-build` to write its acceptance tests first, or `blueprint` first when its shape is
not obvious; then `create-pr brief=docs/work-orders/<feature>/NN-<slug>.md`, so `review-pr`
checks it against that order's criteria only. When an order merges, set its `status: done` and
re-run the script: the new frontier is what can start next.
Done when: the user has the first order's path and the command to see the next ones.

## Never
- Split by layer (schema, then API, then UI) except for the wide-refactor sequence.
- Leave an acceptance test of the brief without an order, or give one to two orders silently.
- Invent acceptance criteria for undecided behaviour; it stays an open point of the brief.
- Publish issues unasked, without a yes to their text, or to a repo the user cannot push to.
- Close, edit or retitle a parent issue or the brief's text.
- Overwrite saved work orders without a yes.
