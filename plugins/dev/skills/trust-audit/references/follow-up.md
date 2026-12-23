# Following up a finding

## Packages
| Finding | Look at | It holds when |
|---|---|---|
| Known vulnerability | the advisory (`https://osv.dev/<id>`), then where the project calls the affected part | that part runs on data someone else controls. For a dev tool, or a part that is never called: lower it, and say so |
| Listed as malware | nothing more | always. If it was ever installed, that machine's keys and tokens need replacing |
| Checksum changed for the same version | the lockfile's git history; whether the registry changed too | nobody can explain it. A move between registries or from sha1 to sha512 can be harmless |
| Another package under this name | `package.json`: an alias is written `npm:<other>@...` there | the manifest does not ask for it |
| Look-alike name | who added it, and the commit message | the well-known package was meant |
| Brand-new package, or a version a few hours old | its repository, its publisher, other packages by them | there is no repository, or it does not match the published code |
| Install script | the script itself, on the registry page or in the repository | it downloads, reads environment variables, or is hard to read. Fetching a prebuilt binary is common: check from where |
| Not on the public registry | the project's registry setting (ask; do not read `.npmrc`) | the name is private and unclaimed: anyone could publish it |
| Licence changed | the project's own licence and how it is shipped | the new one asks for something the project does not do |

An indirect package is fixed through the direct one that brings it in (`npm ls <name>`,
`pnpm why <name>`, `uv tree --invert --package <name>`). Only when that has no newer version, use an
override (`overrides` in npm, `pnpm.overrides`, `constraint-dependencies` in uv), with a note to remove it.

## Workflows
The outsider can open a pull request from a fork, an issue, a discussion or a comment. They cannot
push, start a workflow by hand or approve anything.

| Finding | It holds when | Fix |
|---|---|---|
| Outside text inside a script | the trigger can be started by an outsider, and the field is one they write | put it in `env:` on the step and use `"$NAME"` in the script |
| Fork code with secrets | a step after the checkout runs something the pull request can change: a script, `package.json`, a Makefile, a local action, a config a tool loads | tests on `pull_request`; the part that needs secrets on `workflow_run`, reading only results |
| Comment starts a job | no check of `author_association` or permission, in the job or in the script it runs | check it in the job's `if:` |
| Text into an AI agent | the agent has a write token, secrets, or a shell | read access only, a named list of people who may start it, its output treated as untrusted |
| Self-hosted runner on pull requests | the repository is public, or outsiders can open pull requests | GitHub's runners |
| `secrets: inherit` to another repository | that repository is not yours | pass the secrets by name |
| Action not fixed to a commit | the job has secrets or a write token | the full commit SHA with the version in a comment, or `gh actions-lock`, which writes `.github/workflows/actions.lock` |

To fix an action to a commit: `gh api repos/<owner>/<action>/commits/<tag> -q .sha`, then
`uses: <owner>/<action>@<sha> # <tag>`. Take the SHA from the action's own repository, not a fork.

Two protections of GitHub's own, which the file alone does not show fully:
- `actions/checkout` refuses a fork's code on `pull_request_target` and `workflow_run`: from v7, and in v2 to v6
  since July 2026. A checkout fixed to an older commit does not have it, and neither does `git fetch` or
  `gh pr checkout` in a script. The scripts lower the finding when the version shows it.
- Public repositories block `pull_request_target` by default since 2 December 2026, unless an Actions event policy
  allows it. Ask whether the repository has such a policy; do not lower the finding by guessing. Private
  repositories have no such block.

These are safe, so do not report them: an expression in `if:` or `with:` (unless the action runs it
as a script), numbers, ids and SHAs, `pull_request` from a fork with no secrets, `workflow_dispatch` inputs.

## In CI
```yaml
name: Trust audit
on:
  pull_request:
    paths: ["**/package-lock.json", "**/pnpm-lock.yaml", "**/uv.lock", "**/requirements*.txt", ".github/workflows/**"]
permissions:
  contents: read
jobs:
  audit:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@<sha> # <version>
        with:
          fetch-depth: 0
          persist-credentials: false
      - run: python3 tools/trust-audit/deps.py --base "origin/$BASE"
        env:
          BASE: ${{ github.base_ref }}
      - if: always()
        run: python3 tools/trust-audit/workflows.py --base "origin/$BASE"
        env:
          BASE: ${{ github.base_ref }}
```
Copy the four scripts (`deps.py`, `workflows.py`, `lockfiles.py`, `yamlread.py`) to
`tools/trust-audit/`. Exit code 1 (a HIGH finding) and 3 (something not checked) both fail the job;
to let 3 pass, add `|| [ $? -eq 3 ]`.
