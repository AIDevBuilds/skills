---
name: break-it
description: Use when the user runs /break-it on a change, branch or pull request. Separate adversaries, each in its own worktree with one angle of attack, try to break it; a finding is kept only if its repro is rerun in a fresh tree and fails. Reports what broke and whether it was new; fixes nothing.
disable-model-invocation: true
---

# Try to break a change, keep only what a run proves

A review says what might go wrong. This skill finds out. Adversaries, each with one angle (bad
inputs, existing callers, failing dependencies, security), attack the change in their own copy of
the repository and must show a run where it breaks. Every claimed break is then run again in a
fresh copy, and once more without the change, so the report says what broke, how to see it, and
whether the change caused it. Nothing that was not run reaches the report, and nothing is fixed.

Arguments: nothing (the current branch and working tree against the default branch); a PR
number (check it out first with `gh pr checkout <n>`, after a yes); `base=<ref>`;
`lenses=inputs,callers,failures,security` (override the plan); `claims="..."` (unproven bug claims,
for example from `review-pr`: each goes to the adversary whose lens fits, to be shown in a run or
reported as not broken, before it looks for anything else).

Script, run from the repository root: `python3 <this skill's folder>/scripts/trees.py`, with
`plan`, `create`, `run` and `remove`. It works in the system temp folder and never changes your
working tree, index or branches.

## Steps

### 1. Scope and intent
The scope is the change from the merge base through the working tree, uncommitted and untracked
files included. Write the intent in two or three sentences from the request, the commit messages,
the PR description and any brief in `docs/briefs/`: what the change must do and must not break.
This is what findings are judged against. Ask only when the intent cannot be told from these.
Done when: the intent is written down and shown.

### 2. Plan the adversaries
Run `trees.py plan [--base <ref>]`. It counts changed lines and picks the lenses: `inputs` alone
under 50 lines; `inputs`, `callers` and `failures` above; plus `security` when the change touches
auth, sessions, tokens, SQL, shell calls, file paths from input, parsing or uploads. No changed
lines: stop and say so. Tell the user how many adversaries will run (each is a separate agent),
then go on without waiting.
Done when: the lenses are chosen and announced.

### 3. Give each adversary its own tree
Run `trees.py create --lenses <list>`. Each tree holds the whole change at one snapshot commit,
with dependency folders such as `node_modules` and `.venv` linked in. Check the project's test
command runs in one tree; if it cannot (a build step, a service), say what is missing.
Done when: one tree per lens exists and the test command runs in it, or the gap is stated.

### 4. Start the adversaries
Start one `adversary` agent per lens, all in one message. Give each: its tree path; the diff
command (`git diff <base> HEAD`, run inside the tree); the intent; the test command; and the path
of [lenses.md](references/lenses.md) with its lens named. Each returns at most five findings as
JSON, each with its repro files, command, output and expected result.
Done when: every adversary has returned, or reported that it found nothing.

### 5. Rerun every finding
For each finding, in a fresh tree:
`trees.py run --from <its tree> --files <its files> --name NN-short-title -- "<its command>"`.
Keep it only when the rerun prints the same failure the adversary claimed, and that failure breaks something
written down: the intent, the brief, a test, or what an existing caller relies on. A reproduced
behaviour none of these speak to (NaN, an input the brief never mentions) is **outside the
intent**: list it apart as a question for the user, never as a break. Then run the same with
`--at base`: if it fails there too, it is **already there**, not caused by this change; if the
code is new, the base cannot run it and the finding is new. A claim of a race or a flaky failure gets its command run 20 times in one shell
loop, with the failure count reported. Drop, and count with a reason: did not fail; failed for
another reason (the repro's own error, a missing tool); needs the network or a real account;
an opinion, not a failure.
Done when: every finding is kept with its rerun output, or dropped with a reason.

### 6. Merge and rate
Findings with the same cause are one finding, credited to every lens that found it. Severity:
**high** when the intent is broken; **medium** when an existing caller or stored data breaks;
**low** for the rest. Already-there and outside-the-intent findings are listed apart, after the new ones, and are
not counted as breaks.
Done when: each kept finding has one cause, a severity, and its lenses.

### 7. Report, then clean up
Show the report in the format in [report.md](references/report.md): intent, kept findings with
command and output, already-there findings, and dropped counts per lens. Then run
`trees.py remove`, which deletes only the trees it made and prints where the evidence is kept.
Offer to hand a finding to `root-cause` or `prove-build`, which turn its repro into a regression
test; do not start either.
Done when: the report is shown and `git worktree list` shows no break-it trees.

## Never
- Fix, commit, push or change the user's working tree. The report is the whole output.
- Report a finding that was not rerun in a fresh tree, or that the rerun did not reproduce.
- Run anything against the network, a real service or a real account; adversaries stub them.
- Pad the report with style, naming or "might" comments. No finding is a valid result.
- Call something broken that the intent, brief, tests and callers never asked for.
