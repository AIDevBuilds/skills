# git-safety

A `PreToolUse` hook for Bash. It stops git commands that destroy work or rewrite shared history,
commands that skip the repo's hooks or commit signing, and git settings that make git run another
program. It blocks them before they run and tells Claude why and what to do instead. Everything
else passes untouched.

It parses the command rather than searching its text, and keeps the `VAR=value` settings in
front of each command. It finds a git call inside `&&` and `;`
chains, pipes, `if`, `for`, `{ }`, functions, `$(...)`, `find -exec`, `bash -c '...'`, `sudo`, `env`, `xargs`, `timeout`, `eval`, a heredoc fed to a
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
| `gc --prune=now`, `prune` (without `-n`) | deletes commits that could still be recovered | plain `git gc` |
| `read-tree --reset -u` | overwrites the working tree | `git stash` first |
| `rm .`, `rm -r *` (without `--cached`) | deletes every tracked file | name what to remove |
| `gh repo delete`, `gh release delete`, `gh api -X DELETE` on a repository, branch, tag or release | gone on GitHub for everyone | ask you |
| an alias starting with `!` (`-c alias.x=!...`, `git config alias.x '!...'`) | runs a hidden shell command | run the command directly |

`gh pr merge` is allowed. So is a plain `git push`, including to `main`; a branch ruleset on the server is the right
place to stop that. A command it cannot parse (unbalanced quotes) is blocked only if it mentions
`git`, `.git/hooks`, `.husky`, `no-verify`, `hooksPath` or `gpgsign`.

## Skipping hooks or signing
Pre-commit hooks and signed commits are checks the repo owner chose. An agent that meets a failing
hook should fix what it reported, not switch it off. These are always blocked, and
`GIT_SAFETY_ALLOW` cannot let them through: if you really want to skip a hook, run the command
yourself.

| Skips | Forms caught |
|---|---|
| hooks | `--no-verify` on `commit`, `merge`, `push`, `am`, `rebase`, `pull`; `commit -n`, also inside `-anm` |
| hooks | `-c core.hooksPath=...`, `git config core.hooksPath ...`, the same through `GIT_CONFIG_KEY_n` |
| hooks | `HUSKY=0`, `HUSKY_SKIP_HOOKS`, `SKIP=...` (pre-commit), `PRE_COMMIT_ALLOW_NO_CONFIG`, `LEFTHOOK=0`, `LEFTHOOK_EXCLUDE`, set in front of the command, through `env`, or by an earlier `export` |
| hooks | `rm`, `mv`, `unlink`, `truncate`, `shred` on `.git/hooks/*`, `.husky/` or `.git/config`; `chmod` that takes away the owner's execute bit |
| signing | `--no-gpg-sign`; `-c commit.gpgsign=false`, `-c tag.gpgSign=false`; `git config [--global] commit.gpgsign false` or `--unset`; any change to `gpg.format` or a `gpg.*.program` |

Text inside a commit message is not checked: `git commit -m "explain --no-verify"` passes.

## Settings that run another program
Some git settings name a program git will run, so a harmless-looking `git log` can run anything.
The hook blocks them unless the value is a common safe one, and tells Claude to run the program
directly instead. `GIT_SAFETY_ALLOW` can let one through.

| Setting | Passes when it is |
|---|---|
| `GIT_SSH_COMMAND`, `GIT_SSH`, `core.sshCommand` | `ssh` with options, no shell characters |
| `GIT_PAGER`, `core.pager`, `pager.<cmd>` | `cat`, `less`, `more`, `delta`, `bat`, `diff-so-fancy` |
| `GIT_EDITOR`, `GIT_SEQUENCE_EDITOR`, `core.editor`, `sequence.editor` | `true`, or a known editor such as `vim`, `nano`, `code` |
| `credential.helper` | a known helper (`osxkeychain`, `store`, `cache`, `manager`, `!gh auth git-credential`) |
| `core.fsmonitor` | `true` or `false` |
| `filter.<x>.clean/smudge/process` | `git-lfs` |
| `diff.external`, `GIT_EXTERNAL_DIFF`, `diff.<x>.command`, `merge.<x>.driver`, `core.askpass`, `GIT_ASKPASS`, `core.gitProxy` | never |
| `GIT_CONFIG_PARAMETERS`, `--config-env` | never (the value cannot be read) |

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
| `GIT_SAFETY_MODE=off` | Turns the hook off, all rules included |
| `GIT_SAFETY_ALLOW="<regex>"` | A blocked git command that this matches runs anyway, and you see a note saying so. Example: `"push --force-with-lease origin feature/"`. It never lets a hook or signing skip through. |

## What it cannot see
A hook sees only the command text. It cannot stop a script file, a Makefile target or a git alias
already in your config that runs these commands inside it, and it cannot block a command you
type yourself. For hard isolation, use the Claude Code sandbox as well.

It also runs on `PreSkillShellCommand` (commands a skill runs while it loads) from Claude Code
2.1.332; older versions skip that entry.

## Tests
`python3 -m unittest test_git_safety.py`: 272 commands that must be blocked or allowed, plus
strict mode, the allowlist (and that it never lets a bypass through) and the
hook's input and output.
