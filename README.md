# AIDevBuilds skills

A [Claude Code](https://code.claude.com/docs) plugin marketplace. Each plugin is one shelf: install only the
ones you want.

## Install

```
/plugin marketplace add AIDevBuilds/skills
/plugin install <plugin>@aidevbuilds
```

Update later with `/plugin marketplace update aidevbuilds`.

Each skill and hook has a page with a real example at [skills.aidevbuilds.com](https://skills.aidevbuilds.com)
(source in [`site/`](site/README.md)).

## Shelves

| Plugin | What it holds | Status |
|---|---|---|
| `dev` | Skills and hooks for everyday software work: pull requests, releases, commits, reviews, design before code, test-first building, debugging, restructuring, explaining code, documentation, git and shell safety | 0.26.0 |
| `agent-kit` | Write and test your own Claude Code agents and skills | 0.1.0 |
| `content-pipeline` | Listed, not copied: a full blog and YouTube content pipeline ([repo](https://github.com/AIDevBuilds/claude-content-pipeline)). The skills need a clone, its `./setup.sh` and your own `config.json` | 0.4.0 |

The table is updated as each shelf ships. See [CHANGELOG.md](CHANGELOG.md).

## dev

| Item | Kind | What it does |
|---|---|---|
| `create-pr` | skill | Reads the commits and diff ahead of the target branch, runs the repo's own checks, scans the added lines for secrets, writes a reviewer-first PR with a risk call, links the brief or blueprint it delivers with an acceptance-test table, and pushes and opens it with `gh` only after you approve |
| `release` | skill | Bumps every version field (plugin, marketplace entry, package.json, pyproject, VERSION), writes the changelog entry from commits since the last tag, and commits and tags after you approve; uses a release branch and PR when main is protected. Never pushes |
| `review-pr` | skill | Reviews a PR or local branch with a read-only reviewer that works through eight lenses (bugs, silent failures, types, tests, blast radius, light security, the repo's written rules, and the brief or work order with an acceptance map; `deep` runs them as parallel reviewers), filters weak findings, and reports them by severity with file:line, evidence, a caller-count table and a verdict. Posts one review comment only after you approve |
| `trust-audit` | skill | Checks what a change brings in from outside. One script compares the lockfile (npm, pnpm, uv, pinned `requirements.txt`) with the base: known vulnerabilities, a changed checksum, an entry that downloads another package or version, look-alike and brand-new packages, install scripts, licences. The other reads GitHub Actions workflows for ways a stranger can run code or reach a secret. Each finding is then checked against your code. Installs nothing. Sends the names and versions of public packages to OSV, npm and PyPI; private ones are never sent, and `--offline` sends nothing. Needs `python3` |
| `brief` | skill | Run as `/brief` after a design conversation: writes what was agreed as a short brief (goal, up to 10 stories, decisions, test seams, 3-10 Given/When/Then acceptance tests, out of scope) in `docs/briefs/<slug>.md`, or a GitHub issue when you ask for one. It does not interview you: points the conversation left open are marked `[OPEN: ...]`, never guessed. The other skills read it as the contract |
| `work-orders` | skill | Run as `/work-orders` on a brief or blueprint: splits it into small end-to-end work orders (one behaviour through every layer, not one layer at a time), each with its dependencies, planned files, a verify command and the brief's acceptance tests it owns. A script checks that every acceptance test has exactly one order, that nothing depends in a circle and that orders editing the same files are ordered, then shows what can start now and what can run side by side. Saved to `docs/work-orders/<feature>/`, or as GitHub issues with native "blocked by" links when you ask. Wide refactors are sequenced as add, move, remove |
| `prove-idea` | skill | Try it before you build it (a spike or prototype): writes down one question and the rule that decides it, then answers it with throwaway code in a separate copy of the repo. "Will it work?" gets a script run at the real size; "does the logic hold up?" gets a clickable HTML page plus a checker that visits every reachable state and prints the shortest way to break a rule; "what should it look like?" gets 2-3 layouts on the real page. The code ends on a local `idea/<name>` branch, never pushed or merged, and the script checks that the project's files and packages did not change. The answer is saved to `docs/findings/` after your yes, where `blueprint` reads it |
| `blueprint` | skill | Run as `/blueprint` before a non-trivial change: reads the brief if there is one, traces what the change touches, puts two real shapes side by side (types, signatures, seams, state owners) scored on four questions, writes the agreed one to `docs/blueprints/<slug>.md`, then builds to it and stops to ask when a signature, shared state or scope has to change. Small changes skip it |
| `prove-build` | skill | Builds test first when you ask for it, one vertical slice at a time at seams agreed with you. A script runs and records each step: the new test must fail on its assertion (an import or setup error does not count), then pass with the least code, the suite must stay green, and the test must fail again when the slice's production files are put back as they were. Ends with an evidence table per slice. Refactoring happens only on green |
| `break-it` | skill | Run as `/break-it` on a change: separate adversaries (an `adversary` agent each, one lens: inputs, callers, failures, plus security when the change touches it; one adversary under 50 changed lines) try to break it in their own worktrees in the temp folder. A script reruns every claimed break in a fresh tree and on the base commit, so the report shows the command, the output, and whether the change caused it. Things the brief never asked for are listed as questions, not breaks. Fixes nothing; never touches your working tree |
| `verify-ui` | skill | Ask "does the page work?" or run `/verify-ui` after changing a web page: Claude writes the visitor's steps, and a script does them in a fresh headless browser at 390 and 1280 pixels. Per step it checks what should have changed, page errors, failed local requests, sideways scrolling, images, and controls covered by something else; a step whose result was already there before the click is reported as proving nothing. Starts the project's dev server when none runs and stops only that one. Local pages only, never your own browser or logins. Report and screenshots go to the system temp folder. Uses the project's Playwright and asks before fetching it. Changes no code |
| `prove-done` | skill | Before a "done" report, or as `/prove-done`: lists each claim the closing message will make, picks the run that proves it (a fixed bug needs its original steps repeated, a new test must fail with the fix taken out, a helper agent's report is not proof), runs what is missing, and marks what stays unproven and why |
| `restructure` | skill | Run as `/restructure` on a repository or a folder: a script reads the git history and import lines for groups of files that change together, the callers are read for repeated steps, and up to five candidates are ranked with measured numbers (a "strong" one the numbers do not support is lowered). Writes a markdown and a static HTML report to the system temp folder: a one-page summary for managers (problem, options, risks, decision; no code, no invented estimates), then the detail with before and after diagrams. For the one you pick, it settles what must not change and which tests are replaced, kept or missing, then hands over to `blueprint`. Respects recorded decisions (ADRs). Changes no code |
| `walkthrough` | skill | Explains how a part of the code works, or where new code should live, from code it has read: the path from its entry point with `file:line` for each step, what a reader would guess wrong (docs that disagree with the code included), and what the code does not settle. A script checks every reference first. `trace` runs one existing test and marks the steps it called (Python and Node); `report` writes a static HTML page with the flow drawn to the system temp folder; `save` writes `docs/explanations/<slug>.md` stamped with its commit, so a later run can tell when it is out of date. Changes no code |
| `docsmith` | skill | Writes, repairs or reviews a README or docs page. A script holds every link, heading anchor, path, npm script, make target, option, setting name and licence against the repo and runs nothing. After your yes, the page's own commands run in a clean temporary copy with an empty home folder, servers included. A new page or rewrite can also be given to a fresh subagent that sees only the page, to find what it fails to say. Your repo's own style wins over its rules; `review` reports and changes nothing |
| `prune-comments` | skill | Cleans up the comments of the current change, or of files you name: removes the ones that repeat the code or tell its history, asks before correcting a wrong one, keeps reasons and warnings, and offers a check for rules nothing enforces. A script lists the comments, protects the ones that tools read (`eslint-disable`, `# noqa`, `//go:build`, licence headers and more), and proves afterwards that only comments changed |
| `adversary` | agent | The attacker `break-it` starts, one per lens: works only in its own worktree, no network, and returns only breaks it has run; runs on your session's model |
| `root-cause` | skill | Finds a bug's cause before changing code: one command that shows the bug, a shrunk case, three to five written guesses each with a prediction, tested one probe at a time, with a stop after three disproved. Then a regression test recorded failing with prove-build's script, the fix at the source, and an undo check. Flaky tests are proven by their failure rate over N runs (`run_n.py`), test pollution found by bisecting (`find_polluter.py`). `diagnose` stops at the cause. Guides for Next.js, NestJS and FastAPI |
| `review-lens` | agent | The read-only reviewer `review-pr` starts (one per lens in `deep` mode); runs on your session's model |
| `smart-commit` | skill | Scans the staged files for secrets and junk, proposes a split when unrelated changes are staged together, writes a Conventional Commits message in the repo's own style, and commits after you approve. Never bypasses hooks, amends or pushes |
| `pr-review-reminder` | hook | When `gh pr create` opens a PR, tells Claude the PR number and the review steps to run before handing it over (`review-pr`, then `/security-review`; change with `PR_REVIEW_STEPS`). Silent when no PR was opened. Never blocks. Needs `python3` |
| `fail-first` | hook | Optional, off by default (`FAIL_FIRST=1` or `.claude/fail-first.json`). Records which tests ran and what they reported, and blocks an edit to a source file when no test has failed yet, or when tests are green and the edit adds a function, a class or a branch. Refactors on green pass; anything it cannot judge gets a note, never a block. Shell writes to source files are blocked in favour of the Edit tool. No model call, no network |
| `shell-safety` | hook | On by default. Stops shell commands that name a credential file (`.env`, SSH keys, cloud and CLI logins, also inside `python3 -c` one-liners), deletes and recursive `chmod`/`chown` outside the project and the temp folder (each target resolved through `cd`, `~`, variables, `..`, symlinks and globs; `.git`, the project root and unknown targets blocked too), disk writes, and downloads piped to a shell (`curl ... \| bash`). Each block names its rule and a safer way. `SHELL_SAFETY=0` or `.claude/shell-safety.json` turns it off, allows paths or adds secret patterns. Needs `python3` |
| `prove-done` | hook | On by default. When Claude ends a turn after changing code, compares its closing message with what ran since the last edit: "done" with no check, "tests pass" with no test run, or a failed check left unmentioned is sent back, at most twice per turn, with the project's own check commands named. Subagent edits count; docs, comments and scratch files do not. No model call, no transcript, no network. `PROVE_DONE=0` or `.claude/prove-done.json` turns it off or adds commands. Needs `python3` |
| `git-safety` | hook | Stops git commands that destroy work or rewrite shared history (force push, `reset --hard`, `clean -f`, `branch -D`, discarding checkouts, pruning lost commits, `gh repo delete` and more) before they run, and tells Claude the safer way. Also blocks skipping hooks or commit signing (`--no-verify`, `HUSKY=0`, `core.hooksPath`, `commit.gpgsign false`) and git settings that run another program (`GIT_SSH_COMMAND`, `core.pager`, a `!` credential helper). Parses the command, so `bash -c`, chains and `git -C` do not hide a call. `GIT_SAFETY_MODE=strict` also blocks commits and pushes. Needs `python3` |

```
/plugin install dev@aidevbuilds
```

## agent-kit

| Item | Kind | What it does |
|---|---|---|
| `agent-forge` | skill | Writes, reviews or trims a subagent file, a `SKILL.md` or a `CLAUDE.md` from one template, then lists each rule that nothing enforces. Its lint checks names, descriptions, pinned models, tool lists, size, broken links and steps with no way to tell they are done; it also runs on its own in pre-commit or CI. Needs `python3` |
| `prove-skill` | skill | Tests whether a skill changes what Claude does: 2-3 realistic requests, each run three times without the skill and three times with it, graded by a fresh judge that does not know which is which. A test Claude already passes without the skill is reported as weak. Uses subagent runs, so it costs tokens. Needs `python3` |

```
/plugin install agent-kit@aidevbuilds
```

## How this repo works

- **`dev`** is written and edited here.
- **`agent-kit`** is a copy. It is built and tested in
  [claude-content-pipeline](https://github.com/AIDevBuilds/claude-content-pipeline), where its evals live, and copied here
  by a script. Each copied `SKILL.md` says so at the top. Pull requests that hand-edit a copied file fail CI: send the
  change to the source repo instead.
- Every skill is read in full and tested before it ships. Nothing here reads credentials. `trust-audit` sends the names and versions of public packages for its lookups; no other script or hook sends data anywhere.

## License

[MIT](LICENSE)
