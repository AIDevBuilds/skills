# git-safety

A `PreToolUse` hook for Bash. It stops git commands that destroy work or rewrite shared history
before they run, and tells Claude why and what to do instead. Everything else passes untouched.

It parses the command rather than searching its text. It finds a git call inside `&&` and `;`
chains, pipes, `$(...)`, `bash -c '...'`, `sudo`, `env`, `xargs`, `timeout`, `eval`, a heredoc fed to a
shell, and behind global options such as `git -C dir` or `git -c key=val`. It reads combined short
flags (`-fd`, `-uf`) and shortened long options (`--forc`). A git command that is only mentioned
passes: `echo "never run git push -f"`, a `grep` for it, or a heredoc written to a file.

Needs `python3`. No network, no other packages.

## What it blocks

| Command | Why | What Claude is told to do instead |
|---|---|---|
| `push -f`, `--force`, `--force-with-lease`, `+branch` | rewrites history on the remote | push without force, or ask you |
| `push --delete`, `-d`, `:branch`, `--mirror`, `--prune` | deletes refs on the remote | ask you |
| `reset --hard`, `--merge`, `--keep` | drops uncommitted changes | `git stash` first, or `--soft` / `--mixed` |
| `clean -f` (any form without `-n`) | deletes untracked files for good | `git clean -n` and show you the list |
| `checkout -- <path>`, `checkout .`, `checkout <ref> <path>`, `checkout -f` | overwrites working-tree changes | `git stash` first |
| `switch -f`, `--discard-changes` | same | `git stash` first |
| `restore` without `--staged`, or with `--worktree` | same | `git restore --staged` only unstages |
| `stash drop`, `stash clear` | deletes stashed work | show it and let you decide |
| `branch -D`, `branch -d -f` | deletes unmerged commits | `git branch -d` |
| `tag -d` | can break releases | ask you |
| `reflog expire`, `reflog delete` | removes the way to recover lost commits | ask you |
| `filter-branch`, `filter-repo` | rewrites all history | ask you |
| `update-ref -d` | deletes a ref with no checks | `git branch -d` |
| `worktree remove --force` | drops changes in that worktree | remove without `--force` |
| an alias starting with `!` (`-c alias.x=!...`, `git config alias.x '!...'`) | runs a hidden shell command | run the command directly |

A plain `git push`, including to `main`, is allowed; a branch ruleset on the server is the right
place to stop that. A command it cannot parse (unbalanced quotes) is blocked only if it mentions
`git`.

## Strict mode
`GIT_SAFETY_MODE=strict` is for agents that run without you watching. It also blocks
`commit`, `push`, `rebase`, `cherry-pick`, `revert`, `am`, and `merge` or `pull` while on the
default branch (found from `origin/HEAD`, then `main` or `master`). Claude leaves the change in the
working tree and reports it; you commit.

## Settings
Set these in the environment Claude Code runs in, or in `env` in `.claude/settings.json`.

| Variable | Effect |
|---|---|
| `GIT_SAFETY_MODE=default` | The table above (the default) |
| `GIT_SAFETY_MODE=strict` | Adds the strict list |
| `GIT_SAFETY_MODE=off` | Turns the hook off |
| `GIT_SAFETY_ALLOW="<regex>"` | A blocked git command that this matches runs anyway, and you see a note saying so. Example: `"push --force-with-lease origin feature/"` |

Before 0.8.1 this hook was called `git-guardrails` and the settings were `GIT_GUARDRAILS_MODE` and
`GIT_GUARDRAILS_ALLOW`. The old names still work when the new one is not set, and will be dropped
in a later release.

## What it cannot see
A hook sees only the command text. It cannot stop a script file, a Makefile target or a git alias
already in your config that runs these commands inside it, and it cannot block a command you
type yourself. For hard isolation, use the Claude Code sandbox as well.

It also runs on `PreSkillShellCommand` (commands a skill runs while it loads) from Claude Code
2.1.332; older versions skip that entry.

## Tests
`python3 -m unittest test_git_safety.py`: 119 commands that must be blocked or allowed, plus
strict mode, the allowlist, the old setting names and the hook's input and output.
