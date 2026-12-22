# From a picked candidate to blueprint

## What to ask
Look in the code first; ask only what is left, all in one message, with your best guess beside
each question so the user can answer "yes".
1. What must callers see unchanged: return values, errors, timing, stored data?
2. What is coming in this area in the next month or two that the new shape should make easy?
3. Can all callers move at once, or do some have to keep the old way for a while?
4. For each outside thing the module talks to, which kind is it (below)?

## Kinds of dependency
The kind decides how the new module is tested, and whether a seam is needed at all.

| Kind | Example | What to do |
|---|---|---|
| Plain code in the same process | parsing, pricing rules | move it inside; test through the module's own surface; no seam |
| Has a good local stand-in | a database with a test instance, the file system | keep it inside; run the tests against the stand-in |
| Ours, across a network | another team's service | a small interface the module owns, one real client, one in-memory version for tests |
| Someone else's | payments, email, a model API | the same small interface; tests use a fake; one separate check against the real sandbox |

## Tests: replace, do not pile up
Once the new surface has tests, the old tests of the pieces behind it pin the old shape and make
the next change harder. Sort each existing test into one list:
- **Replaced**: it checks a piece that will be internal. Name the behaviour, so that a new test at
  the surface covers it before the old one goes.
- **Kept**: it already goes through what callers use.
- **Missing**: behaviour callers rely on that no test covers. Write this test before moving code.

## The hand-over text

```
Reshape: <title>
Goal: <one sentence a reviewer could test>
Files: <paths>          Callers: <paths>
Evidence: <the measured numbers, and the commit or caller that shows the cost>
Must stay the same: <what callers see>
Coming soon: <what the shape should make easy, or "nothing known">
Moving callers: <all at once, or in steps>
Dependencies: <each with its kind>
Recorded decisions: <file and what it rules out, or "none">
Tests: replaced <list with the behaviour of each> · kept <list> · missing <list>
Out of scope: <the other candidates>
```

Leave the shape itself open. blueprint compares two, and one of them should be the smallest change
that would help. A move that touches many callers goes from blueprint to `work-orders`, which
sequences it as add the new, move the callers, remove the old.
