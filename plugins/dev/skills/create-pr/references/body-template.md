# PR body template

Open this in step 7. Keep the headings in this order; drop a section only where marked.

```markdown
## Why
<1-3 sentences: the problem or goal, and the outcome. Not a list of files.>

## What changed
- <a logical change, grouped by area; name files only when the name helps the reviewer>
- <...>

## How to verify
- `<command from step 4>`: <its result line, e.g. "42 passed">
- <manual steps, if any, that a reviewer can repeat>

## Acceptance tests
<Only when step 2 found a brief or work order with acceptance tests. Otherwise drop the section.>
| Id | Requirement | Covered by |
|---|---|---|
| AT1 | <quoted from the brief> | `<test file>` "<test name>" (passed in step 4) |
| AT3 | <quoted> | not covered in this PR (<reason, or the work order that covers it>) |

## Risk
<low | medium | high>: <one reason, e.g. "touches only docs", "changes the retry path for
every request", "migrates a table">. Rollback: <revert the PR | revert plus a data fix | ...>

## Breaking changes
<What breaks, who must change what, and how. Write "None." when there are none.>

## Links
<The brief, work order or blueprint this PR delivers (repo-relative path), then Closes #45,
Refs #12 or the issue URL. Drop this section when there are none.>

## Screenshots
<Only when the diff touches UI files (components, templates, styles). Otherwise drop the
section. Leave "TODO: add before and after" for the author; never invent an image.>
```

## Writing notes
- Lead with why. A reviewer who knows why can judge the how.
- "How to verify" lists what was actually run in step 4, with real output. A skipped check is
  listed as skipped, with the reason.
- Risk is about what happens if this PR is wrong in production, not about the size of the diff.
- With a brief, take "Why" from its goal in the reader's words; do not restate it differently.
  An acceptance test is "covered" only by a test that ran in step 4; anything else is listed as
  not covered, with the reason.
- More than 50 commits or 1,000 changed lines: say so under "What changed" and suggest where
  to start reading.
