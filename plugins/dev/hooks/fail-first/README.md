# fail-first

A hook that keeps Claude from writing new production code until a test has been seen failing.
**Off by default.** It is the guard rail for the `prove-build` skill, and works without it.

It watches two things from the hook payloads, never the transcript: which test commands ran and
what they reported, and which files Claude edits. Before an edit to a source file it decides:

| Last test run in this session | Edit to a source file |
|---|---|
| none yet | **blocked**: write a test and see it fail first (or, for a refactor, run the tests first) |
| red: failed on an assertion | allowed; a note if no failing test names the file |
| failed before any assertion (import, setup, compile error) | allowed, with a note: add only what lets the test run |
| ran no tests, or the test command was not found | **blocked** |
| green, and the edit adds a function, a class or a branch, or creates a file | **blocked**: new behaviour needs a failing test first |
| green, and the edit adds none of those (a refactor) | allowed |

Test files, docs, config, files outside the repo and anything it cannot judge are never blocked.
No model call and no network: every decision comes from the test output and the edit itself.

It also blocks shell commands that write a source file (`sed -i`, `perl -i`, `>`, `tee`, inline
Python or Node that writes a file) and asks for the Edit tool instead, so the change can be
checked. A shell write it cannot recognise is not blocked; for a hard rule, also deny those
commands in your permission settings.

Needs `python3`.

## Turn it on
Either:
- `FAIL_FIRST=1` in the environment Claude Code runs in, or in `env` in `.claude/settings.json`
  (`FAIL_FIRST=0` turns it off even where a repo turns it on), or
- a `.claude/fail-first.json` in the repo: `{"on": true}`.

## Settings
`.claude/fail-first.json` can extend the built-in file patterns:

```json
{
  "on": true,
  "source": ["src/**/*.sql"],
  "tests": ["checks/*"],
  "ignore": ["scripts/*", "generated/*"]
}
```

| Setting | Effect |
|---|---|
| `source` | more files to treat as production code (by default: common code extensions) |
| `tests` | more files to treat as tests (by default: `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`, `*_test.go`, `tests/`, `test/`, `__tests__/`, `spec/`, fixtures) |
| `ignore` | files never checked (by default: `docs/`, `.github/`, `.claude/`, `*.config.*`, migrations) |
| `FAIL_FIRST_TEST_REGEX` (env) | more commands to treat as test runs |

Test runs it recognises: pytest, unittest, Vitest, Jest, Mocha, Go, Cargo, RSpec, PHPUnit, and
`npm`/`pnpm`/`yarn`/`bun test`, `make test`, `tox`, `nox`, `dotnet test`, Gradle, Maven, Mix.

## What it keeps
One small JSON file per session in the system temp folder: when each test command ran, its
command (with `VAR=value` settings removed), red or green, and the failing test ids; when source
and test files were edited. Cleared when a session starts or is cleared.

## Tests
`python3 test_fail_first.py`
