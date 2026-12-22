# Report format

```
## break-it: <branch or PR title>  ·  base <short sha>  ·  +A / -D in N files
Lenses: inputs, callers, failures   Adversaries: 3

### Intent
Two or three sentences: what the change must do and must not break.

### Broke (2)
1. **first() crashes on an empty string** · high · `parse.py:2` · found by inputs, callers
   Run: `python3 repro_empty.py`
   Output: `IndexError: string index out of range`
   Expected: an empty field returns "" (the intent: "blank cells are allowed")
   Without the change: passes, so this change caused it.
   Evidence: <temp>/break-it/<id>/evidence/<stamp>/01-empty-string/

### Already there (1)
1. **...** · low · `file:line` · fails with and without the change

### Outside the intent (1)
1. **clamp(5, 0, nan) returns 5** · ran and reproduced, but nothing written says what a NaN
   bound should do. A question for you, not a break.

### Dropped
inputs 1 (did not fail on rerun) · failures 2 (needed the real payment API; an opinion)

### Next
A finding can go to root-cause or prove-build, which turn its repro into a regression test.
```

- Quote the output lines that show the failure; do not paraphrase them.
- No kept findings: say "Nothing broke" (outside-the-intent items may still follow), list what each lens tried in one line, and the dropped
  counts. Do not add style comments to fill the space.
- Flaky findings show the count: "failed 6 of 20 runs".
