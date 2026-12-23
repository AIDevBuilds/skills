---
name: prove-done
description: Use before telling the user that code work is done, fixed, working or passing, and when they ask "is it really done?", "did you test it?" or "is it really faster?". Matches each claim to the run that proves it, runs what is missing, and reports the result.
---

# Match every claim to a run

A closing message is read as fact. "Fixed" makes someone merge, "tests pass" makes them skip
their own run. Most wrong closings are not lies: the tests ran before the last edit, lint ran and
got reported as tests, or a helper said it worked. This skill lines up what the message will say
with what was actually run on the code as it is now.

The `prove-done` hook covers the floor: it sees whether something ran after the last edit. It
cannot see whether that run proves the sentence you are about to write. That is this skill's job.

Arguments: a claim to test ("the export bug is fixed", "this library is 3x faster"), or nothing (the work of this session).

## Steps

### 1. List the claims
Write down what the closing message will tell the user, one claim per line, softer wordings
included ("should be fine now", "that sorts it", a ticked list item). Add each thing the user
asked for that no claim covers.
Done when: every request has a claim, or is marked not done.

### 2. Pick the proof
| Claim | What proves it | What does not |
|---|---|---|
| Tests pass | the suite, or the tests named in the claim, run after the last edit: count and result read | lint, a type check, a run from before the edit |
| A bug is fixed | the steps that showed the bug, repeated: the wrong result is gone | the suite is green (it was green with the bug in) |
| A test guards the fix | the test fails with the fix taken out and passes with it back | the test passes |
| A feature works | the feature used once the way a user would: request sent, command run, page opened | it compiles |
| It builds, types are clean | that command, finished without errors | an editor with no warnings, a passing linter |
| A refactor changed nothing | the suite green before and after, on the same tests | the suite green after, with tests edited along the way |
| It is faster | old and new run in turns, 5 or more times each: follow [speed.md](references/speed.md) | one run of each, a percentage worked out from the code |
| A helper agent finished | its diff read, and the check run here | its report |
| Everything asked for is there | the request or brief read again, point by point | the tests pass |

Use the smallest run that covers the claim; for shared code, the suite. The project's own
commands come first (`package.json` scripts, a Makefile, the README, CI).
Done when: each claim has one command or action next to it.

### 3. Run and read
Run what has not run since the last edit. Read the summary line, not only the exit code: a pipe
hides a failure, and "0 tests" is not a pass. A check that fails is a result: fix it and go
back to the top of this step, or carry it into the report. Never edit a test, skip it or narrow
the run to make a claim true.
Done when: every claim has a result from the code as it is now, or a reason it could not be run.

### 4. Report
Say what is true, with the run behind it: "Fixed: the export with an empty cart now returns a
header row (`npm test`: 41 passed)." Then what fails, with whether it failed before your change
if you checked. Then what was not checked, and why. A claim without proof is reworded to what is
known ("changed, not run: it needs the payment sandbox"), or dropped.
Done when: each sentence that says something works has its run named or is marked unchecked.

## Never
- Call something passing on a run from before the last edit.
- Say a check could not run without having tried it or named what is missing.
- Run something with outside effects (a deploy, a real payment, an email) only to prove a claim:
  say it is unproven and what would prove it.
