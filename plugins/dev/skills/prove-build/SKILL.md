---
name: prove-build
description: Use when the user asks for TDD, test first, red-green, or a failing test before a fix. Builds one slice at a time at agreed seams, each test seen failing on its assertion, then the least code to pass, a check it fails without the change, and refactor on green.
---

# Build it test first, with proof at every step

"I wrote the tests first" is easy to claim and hard to check. A test written after the code tends
to describe what the code does, not what it should do; a test that was never seen failing may
not test anything at all. This skill builds one small behaviour at a time and keeps evidence for
each one: the test failing for the right reason before any production code changes, the same
test passing after, the suite still green, and the test failing again when the change is taken
out. A script runs each of those checks and records the result, so the final report shows
evidence instead of claims.

Arguments: a work order (`docs/work-orders/<feature>/NN-<slug>.md`), a brief, a bug report, or
nothing (use the conversation).

The script: `python3 <skill folder>/scripts/proof_log.py`, run from the repository root (the
skill folder is the folder holding this file). Its subcommands are named in the steps below.

## Steps

### 1. Find the work, the seams and the runner
Read the work order or brief in full: its acceptance tests are the behaviours to prove, its
`verify` line the command that must pass at the end. A bug report gives one behaviour: the
correct result where the bug shows. Seams, the public places a test drives the code from (a
route, an exported function, a command), come from the brief's or blueprint's seam table when
there is one. Otherwise propose them, each with what a test there catches and misses, and agree
them with the user. Find how to run one test and the suite with
[stacks.md](references/stacks.md), then run the suite once. If it is already failing, stop and
show the failures: no red can be proven on a red suite.
Done when: the behaviours, the agreed seams and both commands are listed, and the suite is green.

### 2. Plan the slices
List the behaviours as slices, one test each, in the order they build on each other. A slice is
one behaviour through its seam, not a layer. Write the tests one slice at a time, never all
first: a batch of tests written before any code fixes the design before anything is learned.
Show the list.
Done when: the user has seen the slice list.

### 3. Write one test
`proof_log.py start <n> --name "<behaviour>"` checkpoints the tree. Then write one test at the
seam, following [good-tests.md](references/good-tests.md): it goes through the public interface,
checks one behaviour, and writes its expected value as a literal, never computed the way the code
would. Mock only what [mocking.md](references/mocking.md) allows. When no honest test is possible
(the only path is a live third-party service, real hardware), use the closest check that runs (a
script, a recorded response, a type check) and say why: no test beats a test that only checks its
own mocks.
Done when: one new test exists, and no production file has changed since `start`.

### 4. Red, for the right reason
`proof_log.py red <n> --expect "<assertion message or test name>" -- <one-test command>`. RED
means it failed on its assertion with that text in the output. Not red:
- **Failed before the assertion** (import, missing function, compile error): add the smallest
  stub that lets the test run (the signature, returning a placeholder), then run red again.
- **Passed**: the behaviour already exists or the test misses it. Fix the test. If an earlier
  slice already built it (a boundary such as "exactly 50"), keep the test only as a guard:
  record it with `green <n>`, list it in the report as a guard that was never red, and move on.
  Never edit production code by hand to watch it fail.
- **Failed with other text**: read why before going on; it may be a different bug.
Done when: the script prints RED for this slice.

### 5. Green
Change production code as little as makes this test pass, with the Edit or Write tool, not from
the shell (the optional fail-first hook checks those edits and blocks shell writes). Then
`proof_log.py green <n> -- <one-test command>` and
`proof_log.py green <n> --label suite -- <suite command>` (the package or folder touched, or the
whole suite if it is quick). Never weaken or delete an assertion, or skip a test, to get green.
If the test turns out wrong, say so, fix it, and go back to step 4.
Done when: both print GREEN.

### 6. Undo check
`proof_log.py undo-check <n> --files <production files changed in this slice> -- <one-test command>`
puts those files back as they were at `start`, runs the test, and restores them. The test must
fail again. STILL GREEN means it would pass without the change: it passes by construction or
tests something else. Rewrite it and go back to step 4. Skip only when undoing by file is
impossible (a migration already applied, generated code) or one run takes minutes, and say which.
Done when: the script prints PROVEN, or the skip and its reason are noted for the report.

### 7. Refactor on green
Optional. With every test green, clean up what this slice made: names, duplication, the shape of
the code. No new behaviour. Run the suite with `green <n> --label suite` after each change; a
failure means undo that change, not fix forward.
Done when: the suite is green, or nothing needed cleaning.

### 8. Next slice
Back to step 3 with the next slice. A slice that shows the agreed shape was wrong (a new public
signature, new shared state) stops the loop: say so and agree the change with the user, or with
`blueprint` when one exists.
Done when: every slice in the list has been through steps 3 to 7.

### 9. Report
Run the work order's `verify` command once more. Run `proof_log.py reset`: it prints the
evidence table (per slice: red for the right reason, green, suite, undo check, and each red's
command and failure line), then clears the state. Paste that table into the reply as printed.
Then the files changed, guards, anything checked without a test and why, and skipped undo checks.
Next steps: `smart-commit` for the commit, and in a work order set `status: done` once it merges.
Done when: the script's table is in the reply and the state is cleared.

## Never
- Change production logic for a slice before its red is recorded.
- Write the next slice's test before the current slice is green.
- Count a failure on an import, missing name or setup error as red.
- Weaken, delete or skip a test to get green, or edit the expected value to match the output.
- Claim a slice is proven without the script's RED and GREEN lines for it, or write the evidence
  table by hand instead of pasting the script's.
- Leave files changed by an undo check: if the script reports an incomplete restore, stop and
  restore from the copies it names before anything else.
