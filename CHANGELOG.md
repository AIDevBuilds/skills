# Changelog

One entry per release, per plugin. Newest first. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## dev

### 0.26.0 (2026-12-23)
- New skill `trust-audit`. It starts when you ask if a package, a lockfile change or a workflow is safe, or with `/trust-audit`, and installs nothing.
  - **Packages:** `scripts/deps.py` compares npm, pnpm, uv and pinned `requirements.txt` lockfiles with the base. It finds known vulnerabilities, changed checksums, entries that download another package or version, look-alike and brand-new packages, install scripts and licence changes.
  - **Workflows:** `scripts/workflows.py` finds outside text in scripts, a fork's code run with secrets, comments that start jobs, risky AI agents, actions not fixed to a commit, and missing `permissions`.
  - **What is sent:** names and versions of public packages, to OSV, npm and PyPI. Private packages are never sent; `--offline` sends nothing.
- `prove-done`, hook and skill: "it's faster" now needs a before and after measurement. `scripts/ab_run.py` runs both versions in turn and says faster, slower, no difference or inconclusive.
- `git-safety` blocks more:
  - deletes on GitHub: `gh repo delete`, `gh release delete`, and `gh api -X DELETE` on a repository, branch, tag or release
  - pruning commits that could still be recovered, and `git read-tree` over your working files
  - removing every tracked file at once
- Removed: the old setting names `GIT_GUARDRAILS_*`. Use `GIT_SAFETY_*`.
- `review-pr` runs the `trust-audit` scripts when a lockfile or workflow changed. For a bug it suspects but could not prove, it gives you the `/break-it claims="..."` command to test it.
- `break-it` has a new argument, `claims="..."`: test only these claims.
- `create-pr` suggests `prune-comments` when a change adds more than 15 comments.
- `root-cause`, `verify-ui` and `docsmith` have new wording for when to use them, so they start by themselves more often.
- Every test now also runs on Linux for each pull request.
- Fix: `git-safety` and `shell-safety` did not see a command inside `if`, `for`, `while`, `{ }`, a function or after `!`, so `if true; then git push -f; fi` and `{ rm -rf ~; }` ran. Commands inside `find -exec` are now seen too.
- Fix: more deletes that `shell-safety` let through are blocked:
  - targets from `$(...)` without quotes, from `while read`, `xargs -I{}` or a function argument, and paths in a variable that starts with `~` or `$HOME`
  - `find ~ -exec sh -c 'rm ...'`
  - moving `.git`, or overwriting git's own files in it (`HEAD`, `index`, `refs`, `objects`, `logs`, `packed-refs`). Hooks, `config` and `info/exclude` can still be edited.
- Fix: a download that reaches a shell further down the pipe is blocked: `curl ... | tee x.sh | bash`.
- Fewer false alarms: both hooks refused some commands with an apostrophe or backticks inside a heredoc or quoted text as "could not be parsed". `for` loops over names in the project and `"$(mktemp -d)"` now pass.

### 0.25.1 (2026-12-23)
- Fix: `shell-safety` let some deletes through that destroy the repository's `.git` folder. It now blocks:
  - `find . -delete`, `find . -type f -delete` and `find . -type d -empty -delete` from the project folder, and any other `find` whose conditions reach `.git`. Finds that leave `.git` out still pass, such as `find . -name '*.pyc' -delete`.
  - patterns and lists that match it: `rm -rf .g*`, `rm -rf {.git,dist}`.
- Fix: `shell-safety` and `git-safety` lost track of a command after an escaped or quoted operator, so `find ~ \( -name x \) -delete` was not checked at all.
- Fix: `prove-done` accepted "because there are no tests" as a reason for not running anything in a project that has tests. It now asks once.
- The descriptions inside the hooks match what they do again, and the `shell-safety` pages say what it does not look at.

### 0.25.0 (2026-12-23)
- New skill `prune-comments`. It starts when you ask to clean up or check comments, or with `/prune-comments`. Without file names it stays with the comments of the current change, and older ones the change may have made wrong.
  - **Removes** comments that repeat the code, tell its history, or switch code off.
  - **Asks** before correcting a wrong comment or touching a doubtful one.
  - **Keeps** reasons, warnings and facts from outside. For a rule that nothing enforces, it offers a check.
  - **Proves it:** `scripts/prune_comments.py` compares the code without its comments before and after, and fails when code changed, a file out of scope was edited, or a comment that a tool reads is gone.

### 0.24.0 (2026-12-23)
- New skill `docsmith`: writes, repairs or reviews a README or docs page. It starts when you ask, or with `/docsmith`; `review` reports only, `new` writes from the ground up.
  - **Held against the code:** `scripts/docsmith.py check` compares links, heading anchors, paths (upper and lower case included), npm scripts, make targets, options, setting names and the licence with the repository. It runs nothing from the page.
  - **Commands tried:** after your yes, `try` runs the page's commands in a clean temporary copy with an empty home folder and without your environment variables. `--serve` keeps a server up for the commands after it. Commands that need admin rights, publish or reach a live service are refused.
  - **A fresh reader:** a new page or rewrite can be given to a subagent that sees only the page.
  - **Nothing lost quietly:** true facts stay, and a reason the code cannot confirm is kept and raised with you.
- `brief` and `create-pr` follow the same plain-sentence rules.

### 0.23.0 (2026-12-23)
- New skill `prove-idea` (a spike or prototype). It starts when you ask to try something first, or with `/prove-idea`, and answers one question with throwaway code:
  - **Rule first:** the question and what decides it are written down before any code. `scripts/prove_idea.py` refuses "it works" when nothing was run.
  - **Three kinds:** will it work (a script at the real size), does the logic hold up (one HTML page; `scripts/check_model.mjs` visits every reachable state and prints the shortest way to break a rule), what should it look like (2-3 layouts on the real page).
  - **Separate copy:** a git worktree in the system temp folder, saved at the end as one commit on the local branch `idea/<name>`. Never pushed or merged; no git hooks run. The project's files, branch and packages are compared before and after. `--new-packages` gives the copy its own packages.
  - **Answer:** in the chat, and in `docs/findings/<name>.md` after your yes, always with what the try did not show.
- `blueprint` reads `docs/findings/` before drawing a design, and points to `prove-idea` when one question blocks the choice.
- Site: the "Writes" box on the skill pages shows `<slug>` again; it was dropped from the file names.

### 0.22.0 (2026-12-23)
- New skill `verify-ui`. It starts when you ask whether a local page works or looks right on mobile, or with `/verify-ui`, and changes no code:
  - **Run:** `scripts/verify_ui.mjs run` does the visitor's steps in a fresh headless browser at 390 and 1280 pixels and prints PASS, FAIL or NOT PROVEN, with `report.json` and a screenshot per step in the system temp folder.
  - **Checks:** what each step expects, page errors, failed local requests, sideways scrolling with the element that causes it, images that did not load, and controls covered by another element. A step whose expectations already held before the action proves nothing and is no pass.
  - **`look`** prints the roles and names on a page; **`serve`** starts the project's dev server when none answers and stops only that one.
  - **Limits:** local addresses only unless you name a host; a new in-memory profile, never your browser. It uses the project's Playwright and asks before fetching it.
- `prove-done` hook: a passing `verify-ui` run counts as a check ("it works"), not as "tests pass".

### 0.21.0 (2026-12-22)
- New hook `prove-done`, on by default. When Claude is about to end a turn in which code changed, it compares the closing message with the checks that ran since the last edit:
  - **Sent back:** "done" or "fixed" with nothing run, "tests pass" with no test run after the edit, a failed check the message leaves out, a background check still running. The message names the project's own check commands. A bare "I didn't run anything" is asked about once when the project has checks.
  - **Passes:** a passing check after the last edit, a message that says what still fails, or one that says what prevented the check. At most two times per turn, then the turn ends with a note to you.
  - Tests, lint, type checks, builds and running the code count; a failure hidden by a pipe is read from the output. Edits by subagents and by shell commands count; docs, comments, scratch files and other worktrees do not.
  - Off with `PROVE_DONE=0` or `{"on": false}` in `.claude/prove-done.json`, which can also add check commands and file patterns. No transcript, no model call, no network.
- New skill `prove-done`: before a "done" report, or with `/prove-done`, it matches each claim to the run that proves it, runs what is missing and marks what stays unproven.

### 0.20.0 (2026-12-22)
- New skill `walkthrough`. It starts by itself on "how does this work" and "where should this live" questions, or with `/walkthrough`, and changes no code:
  - **Explain:** follows the path from its entry point, compares docs with code, and lists what a reader would guess wrong and what the code does not settle.
  - **Check:** `scripts/explain.py check` confirms that the named text is on every cited line; a moved line is corrected, a wrong one blocks the write.
  - **`trace`:** `scripts/trace.py` runs one existing test and lists the repository's functions it called (Python in order of first call, Node with counts); those steps are marked "seen running".
  - **`report`:** a static HTML page with the flow drawn between the parts, in the system temp folder (no scripts, no network).
  - **`save`:** `docs/explanations/<slug>.md`, stamped with its commit; `explain.py stale` tells whether the files it cites have changed since.

### 0.19.2 (2026-12-22)
- `prove-build`: `proof_log.py green` accepted a failing run when a pipe or `|| true` hid its exit code (`bash -c "pytest | tail"`). It now also reads the runner's summary (pytest, unittest, Jest, Vitest, Mocha, Go, Cargo) and says NOT GREEN when that reports a failure or an error, or when the test command was not found.
- 5 new tests, 24 in all.

### 0.19.1 (2026-12-22)
- `fail-first` misread some test runs. Fixed:
  - pytest import, collection and fixture errors behind a pipe (`pytest | tail`) counted as green. They now count as failed before any assertion, as does a run that prints `collected 0 items / 1 error`, which counted as an empty run.
  - A syntax error or a missing name counted as a failed assertion when the output held the word "expected" or "assert" (`SyntaxError: expected ':'`, or a quoted source line). Only a runner's own assertion output counts now.
  - A test command that was not found counted as a failed test, or as green behind a pipe. It now counts as no test run, so the edit is blocked, and the message says why.
- 8 new tests, 31 in all.

### 0.19.0 (2026-12-22)
- New skill `restructure`, run with `/restructure` on a repository, a folder or an area. It finds the module worth reshaping and changes no code:
  - **Measure:** `scripts/survey.py hotspots` lists the files changed most, the groups that keep changing together and thin files; `survey.py evidence` gives the commits, importers and tests of one group. Merge commits, the first commit and commits over 40 source files are ignored.
  - **Rank:** at most five candidates. `scripts/report.py` measures each one itself, orders them, and lowers a "strong" candidate its numbers do not support. It writes `report.md` and a static `report.html` (before and after diagrams, no scripts, no network) to the system temp folder. An area with under 30 source files gets the candidates in the chat instead, unless you add `report`.
  - **Summary for managers:** the report opens with one page in plain words: the problem, the decision needed, who is affected, the options from "do nothing" up, the risks, the measured size, and what still has to be confirmed. The script refuses file names, code and time estimates there, and says that time and cost are not estimated.
  - **Hand over:** for the one you pick, it settles what callers must see unchanged, the kind of each outside dependency, and which tests are replaced, kept or missing, then gives `blueprint` a hand-over to design from.
  - Recorded decisions (`docs/adr/` and similar) are read and respected, never written. "No candidate" is a valid result.

### 0.18.0 (2026-12-22)
- New skill `break-it`, run with `/break-it`; it never starts by itself. It tries to break a change and reports only breaks a run shows:
  - **Plan:** `scripts/trees.py plan` counts changed lines since the merge base, uncommitted and untracked files included. One adversary (inputs) under 50 lines, three (inputs, callers, failures) above, plus security when the change touches auth, tokens, SQL, shell calls, parsing or uploads.
  - **Trees:** `trees.py create` snapshots the change as a commit without touching your index or working tree, and adds one worktree per adversary in the system temp folder, with dependency folders linked in.
  - **Proof:** `trees.py run` reruns each claimed break in a fresh tree, then on the base commit, and keeps the repro and output as evidence. A break counts only when it fails again and breaks the intent, the brief, a test or a caller; what none of them speak to is listed as a question.
  - **Report:** breaks by severity with command and output, what was already there, what is outside the intent, and what was dropped and why. `trees.py remove` deletes only the trees it made. Fixes nothing.
- New agent `adversary`: one lens per agent, works only inside its own worktree, no network or real accounts, at most five breaks, each with a command and its output.

### 0.17.0 (2026-12-22)
- New hook `shell-safety`, on by default. It checks every shell command before it runs and blocks:
  - **Secrets (S01-S23):** a command that names a credential file: `.env` files, SSH private keys, `~/.aws/`, `~/.gnupg/`, kubeconfig, certificate stores, `.netrc`, `.git-credentials`, `.npmrc`, `.pypirc`, credentials and service-account files, `secrets/` folders, and Docker, GitHub CLI, gcloud, Azure, Vault, Terraform and Claude Code logins. Matched in the text, so interpreter one-liners are caught. Placeholders such as `.env.example` and public keys pass.
  - **Downloads run unread (D01):** `curl ... | bash`, `bash <(curl ...)`, `bash -c "$(curl ...)"`, and pipes into an interpreter reading code from the input. `| jq` and `| python3 -m json.tool` pass.
  - **Deletes (F01-F07):** `rm`, `unlink`, `shred`, `find -delete`, `find -exec rm`, `rsync --delete` and `chmod`/`chown`/`chgrp -R` outside the project and the system temp folder; the project root, everything in it, or `.git` (`*.lock` files pass); targets that cannot be worked out (an unset variable, `$(...)`, `xargs rm`).
  - **Disks (F08):** `dd` to a device, `mkfs`, `diskutil` erase, redirects to a disk device.
  - **Its own settings (C01):** shell writes to `.claude/shell-safety.json`.
- Targets are resolved the way the shell would: after `cd`, with `~`, variables set in the command, `${VAR:-default}`, `..`, symlinked folders and glob folders. `SHELL_SAFETY=0` turns it off; `.claude/shell-safety.json` turns it off per project, allows more paths, or adds and removes secret patterns.
- `git-safety`'s command parser now carries a bare `VAR=value` forward to later commands, as it already did for `export`. Both hooks share the parser file.

### 0.16.0 (2026-12-22)
- New skill `root-cause`. Run `/root-cause` on a bug report, error or failing test, or `/root-cause diagnose` to stop once the cause is proven and change no code. It finds the cause before any fix:
  - one command that shows the bug, then the smallest case that still shows it;
  - three to five written guesses, each with what a probe will show if it is right, tested one at a time; three disproved means stop and ask;
  - a regression test recorded failing with prove-build's `proof_log.py` before any production change, the fix where the wrong value starts, then green, suite and undo check;
  - temporary logs carry one tag and are removed before the report.
- `scripts/run_n.py` measures a failure rate over N runs; a flaky bug is proven fixed by 0 failures over the same N. `scripts/find_polluter.py` bisects the tests that run before a target to find the one that leaves state behind.
- Guides for Next.js, NestJS and FastAPI, loaded only when the repo uses one.
- Fixed: the `prove-build` description was not valid YAML (an unquoted `: `). The site build now parses every skill's frontmatter and fails on invalid YAML.

### 0.15.0 (2026-12-22)
- New hook `fail-first`, off by default. Turn it on with `FAIL_FIRST=1` or `{"on": true}` in `.claude/fail-first.json`. It records test runs from the hook payloads, never the transcript: the command, red or green, and the failing test ids. Passing runs come from PostToolUse; failing runs come from PostToolUseFailure, whose exit code it reads. Before an edit to a source file:
  - **Blocked:** no test has run yet; or the last run ran no tests; or tests are green and the edit adds a function, a class or a branch, or creates a file.
  - **Allowed:** the last run is red; or tests are green and the edit adds none of those (a refactor).
  - **Allowed with a note:** the last run failed before any assertion; or the failing tests do not name the file.
  - It never blocks test files, docs, config, files outside the repo, or anything it cannot judge.
  - It reads failures from test summary lines even when a pipe hid the exit code.
- `fail-first` also blocks shell writes to source files (`sed -i`, `perl -i`, redirects, `tee`, inline code that writes files) and points to the Edit tool. No model call, no network. `.claude/fail-first.json` can extend the source, test and ignore patterns.
- `prove-build` makes production changes with the Edit or Write tool, so fail-first can check them when it is on.

### 0.14.0 (2026-12-21)
- New skill `prove-build`. It starts when you ask to build test first or red-green, or with `/prove-build` on a work order, brief or bug report. It builds one vertical slice at a time at seams agreed with you, and `scripts/proof_log.py` runs and records the evidence for each slice:
  - **red**: the new test fails on its assertion with the expected text. A failure on an import, setup or compile error does not count, and neither does a run where no test ran.
  - **green**: the same test passes, and the suite stays green.
  - **undo check**: the slice's production files are put back as they were when the slice started, the test must fail again, and the files are restored byte for byte.
  - It understands pytest, unittest, Vitest, Jest and Go output.
- A test that is already green when written is kept only as a guard and reported as such, never forced red by hand. Refactoring happens only on green.
- The reply ends with the script's own evidence table. Evidence lives in the system temp folder, never in the repo.
- References for good tests, what to mock (outside dependencies only), and how to run one test per stack (pytest, Vitest, Jest, Go, NestJS, Next.js).

### 0.13.0 (2026-12-21)
- New skill `work-orders` (`/work-orders`). Splits a brief, blueprint or plan into small vertical work orders in `docs/work-orders/<feature>/NN-<slug>.md`, each with `depends_on`, planned `files`, a `verify` command and the brief's acceptance tests it owns. `scripts/order_graph.py` checks the split before you see it (every acceptance test owned by exactly one order, no unknown or circular dependencies, no two unordered orders editing the same files), writes an `index.md` with a Mermaid graph, and prints what can start now, what can run at the same time and the longest chain. Wide refactors follow an expand, migrate, contract sequence. GitHub issues only when asked: own repo only, public repos flagged, a content check first, native "blocked by" links and sub-issues of a parent brief issue.

### 0.12.0 (2026-12-21)
- New skill `brief` (`/brief`). Turns the current conversation into a short brief: goal, problem, up to 10 stories, decisions, test seams agreed with you, 3 to 10 numbered Given/When/Then acceptance tests, out of scope and open questions. Saved to `docs/briefs/<slug>.md` by default, or published as a GitHub issue on your own repo when you ask for one. It does not interview you: anything the conversation did not settle is marked `[OPEN: ...]` with who must answer, never filled in. A brief that is too big (more than 10 stories, 8 acceptance tests or 3 seams) is pointed at `work-orders` instead of growing. `blueprint`, `create-pr` and `review-pr` read it.

### 0.11.0 (2026-12-21)
- `git-safety` blocks skipping the repo's hooks or commit signing: `--no-verify`, `commit -n` (also inside `-anm`), `core.hooksPath`, `HUSKY=0`, `SKIP=...` and the other hook-manager switches, removing or un-executing files in `.git/hooks` or `.husky`, `--no-gpg-sign`, and turning off `commit.gpgsign` or `tag.gpgSign`. `GIT_SAFETY_ALLOW` cannot let these through. Commit-message text is not checked.
- `git-safety` blocks git settings that run another program (`GIT_SSH_COMMAND`, `core.sshCommand`, `core.pager`, `core.editor`, `sequence.editor`, `core.fsmonitor`, `diff.external`, a `!` credential helper, filter drivers and others) unless the value is a common safe one, such as `ssh -i key`, `less` or `GIT_EDITOR=true`.
- The shell parser keeps the `VAR=value` settings in front of each command, from `env`, and from an earlier `export` in the same command line.

### 0.10.0 (2026-12-21)
- `create-pr` links the work it delivers. It finds the brief, work order or blueprint (`brief=<path or #issue>`, or a file under `docs/briefs/`, `docs/work-orders/` or `docs/blueprints/` that the diff touches or the branch name matches). It takes "Why" from the brief's goal, links it under Links, and adds an Acceptance tests table. A test counts as covering an acceptance test only if it ran in the checks step; the rest are listed as not covered, with the reason. Its report suggests `review-pr` with `brief=`, so the brief lens runs.
- `blueprint` uses the new names of the skills around it: it reads a brief or work order (`docs/briefs/`, `docs/work-orders/`), hands large work to `work-orders` (with `brief` first when there is none), and its template's `Spec:` line is now `Brief:`.

### 0.9.0 (2026-12-21)
- `review-pr` gets two new lenses:
  - **repo-rules**: checks the diff against the repo's own written rules (CLAUDE.md and AGENTS.md on the path to each changed file, CONTRIBUTING, style guides, decision records, review precedents). Each finding names where the rule is written and is marked hard (a written rule) or judgement (a small built-in baseline, never above `check`). Anything a configured linter or formatter already enforces is skipped.
  - **brief**: runs when the review finds a brief, work order, blueprint or closing issue (or `brief=<path or #issue>`). It maps each acceptance test to its code and test (proven, untested, missing). It reports missing or wrong requirements, unrequested behaviour, out-of-scope work, open questions the diff settled silently, blueprint drift, and a goal no user-facing code reaches. Each finding quotes the requirement line.
- The report gains a Brief section with the acceptance map.
- The bugs lens no longer checks repo rules (the new lens owns them). The "taste" exclusion no longer drops a finding that cites a written rule.

### 0.8.1 (2026-12-21)
- Renamed the `git-guardrails` hook to `git-safety`, with its folder, files and messages. Nothing to do after updating: the plugin wires the hook itself.
- Settings renamed to `GIT_SAFETY_MODE` and `GIT_SAFETY_ALLOW`. The old `GIT_GUARDRAILS_MODE` and `GIT_GUARDRAILS_ALLOW` still work when the new name is not set, and will be dropped in a later release.
- 2 new tests (old names still read; the new name wins), 22 in all.

### 0.8.0 (2026-12-21)
- New skill `blueprint` (run it as `/blueprint`; it never starts on its own): designs a change with you before any code is written.
  - It reads the spec for the work if there is one (`docs/specs/` or a linked issue) and keeps its acceptance tests, then traces what the change touches (callers, state owners, tests).
  - It drafts two shapes that differ in where the seam goes or who owns the state. Each lists its types, signatures, seams, error modes and what callers must know.
  - It scores both on four questions (one owner per piece of state, one way per task, what callers must know, call sites changed) and recommends one.
  - The agreed shape is written to `docs/blueprints/<slug>.md`, with the rejected option and the reason.
  - Work too big for one session goes to `split-tickets` instead of being built in one go.
  - During the build it stops and asks when a public signature changes, shared state appears, a second workaround shows up, or something out of scope is needed, and records each change in the blueprint. At the end it checks the diff against the blueprint and runs the spec's acceptance tests.
  - Small changes (one file, about 30 lines, no new type or shared state) skip the ceremony and are done directly.
  - `deep` asks three read-only subagents for a shape each under a different constraint (small surface, easy common case, swappable edges) and compares them side by side.

### 0.7.0 (2026-12-21)
- New hook `git-guardrails` (`PreToolUse`, Bash): blocks git commands that destroy work or rewrite shared history before they run. That covers force and delete pushes, `reset --hard`, `clean -f`, discarding checkouts, switches and restores, `stash drop`/`clear`, `branch -D`, `tag -d`, reflog expiry, `filter-branch`, `update-ref -d`, forced worktree removal, and `!` aliases.
  - It parses the command instead of searching the text, so chains, `bash -c`, `sudo`, `env`, `xargs`, `$(...)`, `git -C` and combined flags do not hide a call, and a command that is only mentioned (`echo`, `grep`, a heredoc written to a file) passes.
  - Each block reason says what was stopped and the safer way (for example `git stash` first, or `git branch -d`).
  - A plain push, including to `main`, is allowed.
  - `GIT_GUARDRAILS_MODE=strict` also blocks commit, push, rebase, cherry-pick, revert, am, and merge or pull on the default branch, for unattended agents. `off` turns the hook off, and `GIT_GUARDRAILS_ALLOW` lets a matching command through with a visible note.
  - It also runs on `PreSkillShellCommand` from Claude Code 2.1.332.
  - 20 tests, covering a table of 119 commands.

### 0.6.0 (2026-12-21)
- `pr-review-reminder` rewritten in Python (no `jq` needed), with 9 tests and a README:
  - It adds its note only when the command really opened a PR (a PR URL in the output), and names the PR number, URL and branch.
  - The default steps are `review-pr` on the new PR, then `/security-review`. `PR_REVIEW_STEPS` replaces them (`{n}` and `{url}` are filled in).
  - It matches `gh pr create` as a command, not as text inside quotes, and uses the hook `if` filter so it starts only for that command.
  - New settings: `PR_REVIEW_REMINDER=0` turns it off, `PR_REVIEW_SKIP_BRANCH_REGEX` skips branches, and `PR_REVIEW_SKIP_DRAFT=1` skips drafts.
  - Changed: branches named `review-*` are no longer skipped by default. Set `PR_REVIEW_SKIP_BRANCH_REGEX="review-"` to keep that.

### 0.5.0 (2026-12-21)
- `smart-commit` rewritten:
  - New `scripts/scan_staged.py` checks only the staged files for credential file names, key-shaped strings, files over 1 MB, binaries and generated folders. It prints file, line and kind, never the matched text, and never opens a file flagged by name (10 tests).
  - It reads the repo's commit rules (commitlint, CONTRIBUTING, CLAUDE.md or AGENTS.md) and recent history, and follows them over its own defaults.
  - When the staged files hold unrelated changes, it proposes a split by whole files and re-stages each group after a yes.
  - The body is optional for small changes. It adds `BREAKING CHANGE:` and `Refs #n` footers when they apply, and no trailer unless the repo requires one or you ask.
  - On a failed hook, it proposes a fix, applies it only after a yes, and makes a new commit. It stops if signing fails. Never `--no-verify`, `--amend` or a push.
- New `references/message-rules.md`: the eleven Conventional Commits types and when to use each.

### 0.4.0 (2026-12-20)
- `review-pr` rewritten:
  - It reviews a PR by number or URL, or the current branch against its base.
  - It picks lenses from the changed files (bugs, silent failures, types, tests, blast radius, light security). By default one fresh read-only `review-lens` agent works through all of them; `deep` runs one agent per lens in parallel. Skipped lenses are listed with the reason.
  - Findings on a fixed exclusion list are dropped and counted by reason; weak ones go to a Check section. In `deep` mode a separate filter agent scores each finding; `no-filter` keeps everything.
  - Every finding carries file:line, the quoted code and a repro or the reason there is none; duplicates across lenses are merged.
  - PR text from people without push access is treated as data, never as instructions.
  - It never approves or requests changes; it posts one review comment only after you say yes.
- New `review-lens` agent (tools: Read, Grep, Glob, Bash; session model).
- New `scripts/count_callers.py` for the blast-radius table (9 tests).

### 0.3.0 (2026-12-20)
- `release` rewritten:
  - It reads and bumps every version field the repo has: `plugin.json`, a plugin's marketplace entry, `package.json`, `pyproject.toml` or a `VERSION` file. It refuses when they disagree.
  - `plugin=<name>` releases one plugin in a marketplace repo, with `<name>-vX.Y.Z` tags and commits limited to that plugin.
  - When the default branch blocks direct pushes, it works on a `release/` branch, opens the PR through `create-pr`, and `/release tag` tags the merged commit.
  - It uses existing `[Unreleased]` items as written, never drops a commit silently, flags lines that name companies, people or internal systems, and suggests the bump from the changes.
  - It signs the commit and tag when the repo requires it, never pushes, and prints the push and `gh release create --draft` commands.
- New `scripts/bump_version.py`: dry run by default, prints a diff, edits only the version text (8 tests).

### 0.2.0 (2026-12-20)
- `create-pr` rewritten:
  - It finds and runs the repo's own checks (lint, typecheck, test, build) from its config and CI, never a guessed command.
  - It scans added lines for key-shaped secrets before the preview.
  - It warns about unsigned commits when the target branch requires signatures.
  - It only uses labels the repo already has.
  - The PR body leads with why, then how to verify with real command output, a one-line risk call with rollback, and linked issues.
  - One `yes` now pushes the branch (never force) and opens the PR. PRs open ready for review; `draft=yes` opens a draft.

### 0.1.1 (2026-12-20)
- `smart-commit` now triggers on a plain "commit my changes": its description says to use it instead of running `git commit` directly. Before, it triggered in 0 of 7 test runs; now 3 of 3.

### 0.1.0 (2026-12-20)
- First release: `create-pr`, `release`, `review-pr` and `smart-commit` skills, and the `pr-review-reminder` hook.

## agent-kit

### 0.1.0 (2026-12-23)
- First release: `agent-forge` and `prove-skill`, copied from AIDevBuilds/claude-content-pipeline, where they are built and tested.

## Marketplace

### Unreleased
- Docs site: a plugin switcher in the header (in the menu on phones) shows one plugin's pages at a time. The home page has a card per plugin, and each plugin has its own page with its version, install command and full list. Addresses of existing pages are unchanged.
- New plugin `agent-kit`. The planned `writing` plugin is dropped.
- The tests, the page check and the home page counts cover every plugin, not only `dev`.
- Lists `content-pipeline` 0.4.0 from AIDevBuilds/claude-content-pipeline, pinned to commit c88d333.
- CI: pull requests fail when a copied plugin (`agent-kit`) differs from what the source repo's publish script produces.
- Docs site in `site/` (Starlight), for skills.aidevbuilds.com; local only for now (`npm run dev`). A page per skill and hook in four layers (at a glance, a real with-and-without example, how it works, reference), the two workflows, a basics page for newcomers, and the changelog. Look matched to aidevbuilds.com.
- CI: pull requests fail when a skill, hook or agent has no page on the docs site, or the site does not build.
- The docs site has no "Edit page" link.
- Each plugin's page shows how many skills, hooks and agents it ships, counted from its folders at build time, with the latest release and the licence.
- Every docs page ends with a "Get new skills by email" link to the AIDevBuilds newsletter (a plain link, no form).
- The docs site is published to skills.aidevbuilds.com through GitHub Pages on every merge to main that changes the site, a plugin or the changelog.

### 0.1.0 (2026-12-20)
- Marketplace created. No plugins listed yet.
