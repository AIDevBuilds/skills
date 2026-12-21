# Lens: bugs

Question: does the changed code do what it claims, for every input it can receive?

Read the diff, then the full functions it touches, and the callers of anything whose signature
or return value changed.

Look for:
- Conditions that are inverted, off by one, or miss a case (empty, null, zero, negative,
  duplicate, unicode, time zones).
- A value used before it is set, the wrong variable, a copy where a reference was meant.
- Order and concurrency: two writers, a check then an act with a gap between, a missing await.
- Contracts: a renamed or removed export, a changed parameter or return shape, a changed
  default, a schema change without a migration, a changed status code or error type.
- Units and formats: seconds and milliseconds, cents and amounts, inclusive and exclusive ends.
- Repo rules: anything in CLAUDE.md or the contributing guide that the change breaks.

For each bug, give a repro: a command, a test, or the exact input. If you cannot run one, say
why, and the finding is marked unverified.

Do not report: style, naming, or what you would have written differently.
