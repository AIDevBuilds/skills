# Exclusions and the filter pass

## Dropped without scoring
Count each by its reason in the report's "Filtered out" line.

1. **Unbounded load with no path.** "Possible DoS", "add rate limiting" or "could use a lot of
   memory" with no input traced from outside to the costly code.
2. **Resource tidiness.** An unclosed handle or a missing cleanup that cannot corrupt data or
   leak to another user. Mention it as a suggestion in the summary, not as a finding.
3. **Memory safety in a safe language.** Buffer or use-after-free claims outside C, C++ and
   `unsafe` Rust.
4. **Docs, tests and fixtures.** Findings inside them, unless the test itself is wrong (asserts
   nothing, or asserts the bug).
5. **Attacker already inside.** Issues that need someone who can already write to the repo, its
   config or its deploy pipeline.
6. **Taste presented as risk.** Naming, layout or "could be cleaner" with no behaviour change,
   unless the repo-rules lens cites a written rule or a baseline id for it.
7. **Settled by a precedent.** The repo's `.claude/review-precedents.md` says this pattern is the
   house way.

When a missed bug is traced back to one of these rules, narrow the rule.

## Filter pass
Brief for the filter agent. It sees the findings that survived the list above.

For each finding, on its own, without weighing it against the others:
1. Open the file at the line given. Does the quoted evidence match the code? If not, drop.
2. Is the claim about the changed lines, or about code the change touches? Pre-existing issues
   the change does not affect: drop, or keep as `check` if the change makes them more likely.
3. Could the described failure happen with an input the code can actually receive? Follow the
   callers far enough to say.
4. Score 1-10 for "a careful maintainer would agree this needs action", and give one sentence.

Return `[{"id": <index>, "keep": true|false, "score": n, "reason": "..."}]`.
