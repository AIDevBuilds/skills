# Finding the repo's own checks

Open this in step 4. Use only commands the repo defines. When several sources define the same
check, prefer the one CI runs.

| Where to look | What counts as a check |
|---|---|
| `package.json` `scripts` | `lint`, `typecheck` or `type-check`, `test`, `build`; run with the lockfile's tool (`pnpm-lock.yaml` → pnpm, `yarn.lock` → yarn, `bun.lockb` → bun, else npm) |
| `Makefile` | targets named `lint`, `check`, `test`, `build` |
| `pyproject.toml` | `[tool.ruff]` → `ruff check .`, `[tool.mypy]` → `mypy .`, `[tool.pytest.ini_options]` or a `tests/` folder → `pytest`; prefer the project's runner (`uv run`, `poetry run`, `hatch run`) when its lockfile exists |
| `tox.ini`, `noxfile.py` | the default env or session |
| `Cargo.toml` | `cargo clippy`, `cargo test`, `cargo build` |
| `go.mod` | `go vet ./...`, `go test ./...`, `go build ./...` |
| `.github/workflows/*.yml` | the `run:` lines of the job that runs on `pull_request`; the best guide to what reviewers expect |
| `CONTRIBUTING.md`, `CLAUDE.md`, `AGENTS.md` | any "before you open a PR, run ..." instruction |

Rules:
- A command that needs secrets, a database or network services the machine does not have is
  skipped with that reason, not run and failed.
- A check that takes longer than about five minutes: ask before running it.
- Never install dependencies to make a check run; report that it was skipped because they are
  missing.
- Report each check as `passed`, `failed` or `skipped (<reason>)`, with the exact command.
