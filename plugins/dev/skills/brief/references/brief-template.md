# Brief template

Copy everything below the line. Replace each `<...>`. A section with nothing in it says "none";
it is never deleted, so a reader knows it was considered.

---

```markdown
---
id: <slug, same as the file name>
status: draft            # draft while any [OPEN: ...] is left, agreed after the user's yes
created: <YYYY-MM-DD>
seams: [<seam 1>, <seam 2>]
acceptance: <number of acceptance tests>
links:
  blueprint: <docs/blueprints/<slug>.md, or none>
  issue: <link, or none>
  other: [<a finding in docs/findings/, a decision record, ...>]
---

# <Title: what changes for whom, in plain words>

## Goal
<One sentence a reviewer could test. "Customers can download any past invoice as a PDF from the
billing page", not "improve invoices".>

## Open questions
- [OPEN: <question> (<who answers>)]
<or "none">

## Problem
<What is wrong or missing today, told from the side of the person who has the problem. Two to
five sentences.>

## Stories
1. As a <role>, I want <capability>, so that <benefit>.
<At most 10. More means the brief should be split.>

## Decisions
- <A decision the conversation made: behaviour, interface, data shape, contract, limit.>
- <A rule from a decision record this work must follow: "per docs/adr/0004, no new public
  endpoints without versioning".>
<No file paths or line numbers. A short code block only when a type, schema or state machine
states the decision more exactly than words.>

## Seams
| Seam | What a test there catches | What it misses |
|---|---|---|
| <e.g. `GET /invoices/:id/pdf`> | <...> | <...> |

## Acceptance tests
- **AT1** (<seam>): Given <starting state>, when <action>, then <observable result>.
- **AT2** (<seam>): Given ..., when ..., then ....
<3 to 10. Each result is something a test can see at the named seam. Nothing undecided.>

## Out of scope
- <What this work does not do, even though someone might expect it to.>

## Notes
<Anything a builder needs that fits nowhere above: a constraint, a deadline, prior art in the
repo to copy. Or "none".>
```

## Checks before showing the draft
- Every acceptance test traces to a decision in the conversation or a repo file.
- Every story is covered by at least one acceptance test, or the gap is an open question.
- No `[OPEN: ...]` is answered anywhere else in the brief.
- Nothing in "Out of scope" appears in a test or decision.
- The glossary's terms are used for the things it names.
