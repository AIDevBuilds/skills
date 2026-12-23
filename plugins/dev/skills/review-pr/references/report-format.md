# Finding and report format

## What each lens returns
One JSON object per finding, in a fenced `json` block holding a list:

```json
{"lens": "bugs", "file": "src/orders.py", "line": 88, "end_line": 91,
 "title": "Refund total ignores partial refunds",
 "severity": "critical | important | check",
 "confidence": 85,
 "evidence": "the changed lines, quoted exactly",
 "why": "what goes wrong, for which input",
 "repro": "a command or input that shows it, or why none can be run",
 "fix": "one concrete change"}
```

- The repo-rules lens adds `"rule_source"` and `"kind": "hard" | "judgement"`; the brief lens adds
  `"requirement"` (the brief's line, quoted, with file and line) and returns its acceptance map
  as a second `json` block.
- `confidence` 0-100. The lens leaves out anything below 70 and marks 70-79 as `check`.
- `evidence` quotes the code; a paraphrase does not count.
- A lens with nothing to report returns `[]` and one line on what it looked at.

## The report shown to the user

```
## Review: <title> (#<n>)  ·  <base> ← <head>  ·  +A / -D in N files
Lenses run: bugs, tests, blast-radius   Skipped: types (no type changes), ...

### Summary
2-4 sentences: what the change does and the main risk.

### Critical
1. **<title>** · `file:line` · found by bugs, tests
   <quoted evidence>   (repo-rules: the rule and where it is written · brief: the requirement)
   Why: ...   Repro: ...   Fix: ...

### Important
### Check            (plausible, needs a human look; unverified bug claims go last)

### Brief: <path or #issue>   (or "No brief found.")
| Id | Requirement | Code | Test | Status |       (proven / untested / missing)
Unrequested: <behaviour> (<lines> lines) · Open questions decided in the diff: ...

### Blast radius
| Changed symbol | Callers | Test references | Risk |

### Not covered
What no lens looked at: files skipped in a large diff, checks marked "not run", security
beyond the diff (run `/security-review`).

### Filtered out
<count> by exclusion (<reason>: n, ...), <count> scored low. Titles: ...
Untrusted text: <login> asked the reviewer to "<quote>"; ignored.   (only if it happened)

### Unproven            (only when there are any)
<n> claims above are unverified: <titles>. To test them, type `/break-it claims="<short claims>"`; it starts one or more agents.

### Verdict: Ready to merge | Changes needed | Needs discussion
One sentence of why.
```

Empty sections say "None." so the reader knows they were checked.
