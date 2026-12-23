# prove-done

A hook that stops Claude from ending a turn with "done", "fixed" or "tests pass" when nothing was
run after its last code edit. On by default. Claude is told what is missing and which checks the
project has, runs one, and reports the real result.

It keeps a small record from the hook payloads, never the transcript: which code files were
edited, which checks ran, and how they ended. When Claude is about to end its turn, it compares
that record with the closing message:

| Since the last code edit | Closing message | What happens |
|---|---|---|
| a check ran and passed | anything | passes |
| nothing ran | claims nothing (a question, an explanation) | passes |
| nothing ran | "done", "fixed", "I've updated..." | **sent back** |
| nothing ran | says it was not run, and why it could not be | passes |
| nothing ran | only says it was not run, and the project has its own checks | **sent back once**, then passes |
| no test ran (lint did, or tests ran before the edit) | "all tests pass" | **sent back** |
| no old-against-new comparison ran, or it did not come out faster | "now 3x faster" | **sent back once** |
| a check failed | does not mention it | **sent back** |
| a check failed | says what still fails | passes |
| a check is still running in the background | does not say so | **sent back** |

At most twice per turn. After that the turn ends and you see a one-line note, so it can never
loop. Turns that change no code are never touched: docs, config, comments, scratch files in the
temp folder and other agents' worktrees do not count as code edits.

Subagents are not stopped, but what they edit and run counts, so the main conversation has to
check their work before it says "done".

Needs `python3`. No model call, no network.

## What counts as a check
- **Tests:** pytest, unittest, Vitest, Jest, Mocha, Playwright, Cypress, Go, Cargo, RSpec,
  PHPUnit, `npm`/`pnpm`/`yarn`/`bun test`, `make test`, tox, Gradle, Maven, `dotnet test` and more.
- **Lint, type checks, builds:** ESLint, Ruff, Biome, `tsc`, mypy, Pyright, `go vet`, Clippy,
  `npm run lint`, `typecheck`, `build`, and so on.
- **Running the code:** `python3 app.py`, `node demo.js`, `./script.sh`, `curl localhost:...`.
  Enough for "it works", never for "tests pass".
- **A page check:** a `verify-ui` run, by the verdict its script prints. The same limit applies.
- **A speed comparison:** `ab_run.py` from the `prove-done` skill, by its verdict, or `hyperfine`.
  "Should be faster" and "not measured" are not claims and pass.

A failure hidden by a pipe (`npm test | tail`) is read from the output. A failing suite is not
cleared by a green run of one other test, or by lint. A command that only mentions a runner
(`grep pytest`, `echo "npm test"`), an install, `--version`, or a run that found no tests does not
count.

## Settings
Turn it off with `PROVE_DONE=0` in the environment Claude Code runs in (or in `env` in
`.claude/settings.json`), or per project in `.claude/prove-done.json`:

```json
{
  "on": true,
  "checks": ["\\./verify\\b"],
  "code": ["*.tf"],
  "ignore": ["generated/*"]
}
```

| Setting | Effect |
|---|---|
| `on` | `false` turns it off for this project |
| `checks` | more commands that count, as regular expressions |
| `code` | more files that count as code |
| `ignore` | files whose edits never count |

## What it cannot see
- Whether the check that ran covers the change. The `prove-done` skill handles that part.
- A closing message in another language, or worded in a way its word lists miss: it passes.
- A shell command that changes code in a way it does not recognise (`git checkout`, a code
  generator, a formatter), and checks made with other tools, such as a browser (a
  `verify-ui` run does count).

## What it keeps
One file per session in the system temp folder (`prove-done/`): times, edited file paths, check
commands with `VAR=value` settings removed, and results. Deleted when the session ends.

It uses `../fail-first/runs.py` to read test output, so keep both folders if you copy it.

## Tests
`python3 test_prove_done.py`
