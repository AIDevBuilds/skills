---
name: root-cause
description: 'Use before fixing or debugging anything, however small: "fix the bug in cart.py", "it crashes when...", "this test fails sometimes", "why is this wrong?". Shows the bug with a command, finds the cause, fixes it at the source and adds a regression test seen failing. Not for new features.'
---

# Find the cause, then fix it once

A fix made before the cause is known usually moves the symptom: the error goes away at the spot
that was patched and comes back somewhere else, or the fix is a guard that hides a wrong value
made three calls earlier. This skill finds the cause first. It builds one command that shows the
bug, shrinks the case, writes down three to five guesses that each predict something checkable,
and tests them one at a time. Only then is the bug fixed, at the place the wrong value starts,
with a test that fails before the fix and passes after.

Arguments: a bug report, error, failing test or issue (`#12`), or nothing (use the conversation);
`diagnose` (stop once the cause is proven and written up; change no code).

Scripts in this skill's folder (the folder holding this file), run from the repository root:
`scripts/run_n.py` (failure rate over N runs) and `scripts/find_polluter.py` (which test leaves
state that breaks another). The regression test uses prove-build's `proof_log.py`, in
`<this skill's folder>/../prove-build/scripts/`.

## Steps

### 1. Read everything first
Read the whole error: message, stack, the first frame in this repo's code, and the lines around
it in logs. Note when it started and what changed then (`git log --since`, the last merged PRs,
a dependency bump). Mask tokens, cookies and keys in anything you show. A bug that needs
production data or credentials gets a request for a redacted sample, never a read of a
credential file.
Done when: the symptom is stated in one sentence with where and when it shows.

### 2. Build a loop that shows the bug
One command that fails while the bug is there and would pass without it: a failing test is best,
then a script, a curl call, a CLI run with a fixture. [loops.md](references/loops.md) lists them
in order of preference. Run it and show it failing. It should be quick and give the same result
every run. A flaky bug: measure the rate with `run_n.py -n 50 -- <command>` and follow
[flaky.md](references/flaky.md). No loop possible: stop and say what is missing (data, access,
a device) instead of guessing.
Done when: the command has run and shown the bug, with its output quoted.

### 3. Shrink it
Remove inputs, steps, data and config until each thing left is needed for the bug to show. A
smaller case usually names the cause by itself.
Done when: removing anything more makes the bug disappear.

### 4. Write the guesses down
Three to five hypotheses, most likely first, each naming a cause and what a probe will show
when it is right ("the cache is not cleared; a log in `get_total` shows a hit after removal").
Each one must be possible to prove wrong. When the shrunk case or the code names the cause
outright, one hypothesis is enough: say so, and still confirm it with a probe. Start the
hypothesis log from [hypotheses.md](references/hypotheses.md) and show it; do not wait for an
answer.
Done when: the log lists the hypotheses, each with its prediction and the probe that tests it.

### 5. Test them one at a time
Take the top hypothesis and change one thing per probe. Probes:
- **Trace backwards**: from the wrong value to the line that first made it; the cause is where
  it starts, not where it shows.
- **Boundaries**: in a request that crosses layers (route, service, database, queue), log what
  goes in and out of each to find the layer where it turns wrong.
- **Compare**: a path that works (another endpoint, an older commit, `git bisect`) against the
  one that does not.
- **Debugger or tagged logs**: logs carry one tag, such as `[RC-7f3a]`, so step 7 finds them all.
- **Stack guides**: [Next.js](references/probes-nextjs.md),
  [NestJS](references/probes-nestjs.md), [FastAPI](references/probes-fastapi.md), loaded when the
  repo uses one.
Record each result in the log: confirmed, disproved, or unclear and why. **Three hypotheses
disproved, or three fixes reverted, means stop**: write what is known and what was ruled out, and
ask. The problem may be in the design, not in one line.
With `diagnose`, finish here: the log, the cause in one sentence, and where a fix would go.
Done when: one hypothesis is confirmed by a probe whose result the others cannot explain.

### 6. Regression test, then the fix
No production code changes until the red is recorded. In this order, with
`P=<this skill's folder>/../prove-build/scripts/proof_log.py`:
1. `python3 $P start 1 --name "<the bug>"`
2. Write a test at the seam where the bug shows to a user.
3. `python3 $P red 1 --expect "<the symptom text>" -- <one-test command>`: must print RED.
4. Fix at the source found in step 5, not where the symptom appeared, with the Edit tool.
5. `python3 $P green 1 -- <one-test command>`, then
   `python3 $P green 1 --label suite -- <suite command>`.
6. `python3 $P undo-check 1 --files <fixed files> -- <one-test command>`: must print PROVEN.

A flaky bug is proven by its rate instead: the step 2 `run_n.py` command before the fix and after,
with the same N, and 0 failures after. No seam where a test can see the bug is itself a finding:
report it, and use the step 2 loop as the check.
Done when: the script shows red, green, suite and undo check, or the rate went to 0 of N.

### 7. Clean up and report
Remove every tagged log (`grep -rn "RC-7f3a"` finds none), every throwaway script or harness,
and debugger statements; run the suite once more. Report: the cause in one sentence, the
hypothesis log, the evidence table from `proof_log.py reset`, the files changed, and a commit
message that names the cause. Offer, do not add, checks at other layers that would have caught
the bad value earlier.
Done when: no probes are left and the report is shown.

## Never
- Change code to fix the bug before a probe has confirmed the cause, or before the regression
  test's red is recorded.
- Fix at the symptom (a guard, a retry, a try/except, a longer sleep) when the cause is elsewhere.
- Test two hypotheses with one probe, or keep going past the stop rule.
- Leave tagged logs, debugger statements or throwaway harnesses in the change.
- Open credential files or paste unmasked secrets, logs with tokens, or customer data.
