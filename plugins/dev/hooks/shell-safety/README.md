# shell-safety

A `PreToolUse` hook for Bash, on by default. It stops three kinds of shell command before they
run, tells Claude why, and names a safer way:

- commands that name a credential file (`.env`, SSH keys, cloud and CLI logins);
- deletes and recursive changes outside the project and the system temp folder;
- a downloaded script run straight in a shell (`curl ... | bash`).

Everything else passes untouched. Git commands are not its job: [git-safety](../git-safety/)
covers those.

Needs `python3`. No network, no other packages.

## What it blocks

| Rule | Blocks | Example |
|---|---|---|
| S01-S23 | a command that names a secret: `.env` and `.env.local`-style files, SSH private keys and `~/.ssh/`, `~/.aws/`, `~/.gnupg/`, kubeconfig, `*.pem`/`*.p12`/`*.pfx`/`*.jks`, `.netrc`, `.git-credentials`, `.npmrc`, `.pypirc`, `credentials.json`, service-account and OAuth client-secret files, `secrets/` folders, Docker, GitHub CLI, gcloud, Azure, Vault, Terraform and Claude Code logins | `cat .env`, `python3 -c "open('.env').read()"` |
| D01 | a download run straight in a shell or interpreter | `curl ... \| bash`, `bash <(curl ...)`, `bash -c "$(curl ...)"`, `curl ... \| tee x.sh \| bash` |
| F01 | deleting `/`, your home folder or a folder above it | `rm -rf ~`, `find / -delete` |
| F02 | deleting outside the project and the temp folder | `rm -rf ../shared`, `rm ~/notes.txt` |
| F03 | deleting the project folder itself, everything in it, or `.*` | `rm -rf .`, `rm -rf *` in the root |
| F04 | deleting inside `.git`, also by a pattern or a `find` from the project folder (`*.lock` files are allowed); moving `.git` or overwriting git's own files in it | `rm -rf .git`, `rm -rf .g*`, `find . -delete`, `find . -type d -empty -delete`, `mv .git old`, `> .git/HEAD` |
| F05 | a target that cannot be worked out | `rm -rf "$DIR/"` with `DIR` unset, `rm -rf $(cat list.txt)`, `rm -rf "$1"` in a function |
| F06 | targets that come from the input: `xargs rm`, a `while read` loop | `find . -name x \| xargs rm -rf` |
| F07 | `rsync --delete` to a remote folder | `rsync -a --delete ./site/ host:/var/www/` |
| F08 | writing to a disk device or formatting one | `dd of=/dev/disk2`, `mkfs`, `diskutil eraseDisk`, `> /dev/sda` |
| C01 | changing its own settings file | `echo '{"on": false}' > .claude/shell-safety.json` |
| P01 | a command it cannot parse that mentions `rm`, `find`, `dd`, `curl` and similar | unbalanced quotes |

Deletes cover `rm`, `unlink`, `shred`, `find -delete` and `find -exec rm`, `rsync --delete`, and
`chmod`/`chown`/`chgrp -R`. Each target is resolved the way the shell would: the folder after any
`cd`, `~`, `$VARS` set in the command or the environment, `${VAR:-default}`, `..`, symlinked
folders, and the folder a glob expands in.

Allowed: anything inside the project (`rm -rf node_modules`, `rm -f *.log`,
`find . -name '*.pyc' -delete`), anything in the system temp folder, committed placeholders
(`.env.example`), public keys (`id_ed25519.pub`), `curl ... -o file`, and a download piped to a
tool that reads it as data (`| jq`, `| python3 -m json.tool`).

A `find` that starts at the project folder is worked out on the names every `.git` folder has: it
passes when its conditions leave them out. `find . -path ./.git -prune -o -type f -delete` does not:
`-delete` looks at the contents of a folder first, so `-prune` comes too late, and macOS `find` then
empties `.git`. Use `-not -path '*/.git/*' -not -name .git`.

Commands are found inside `if`, `for`, `while`, `{ }`, functions, `!`, `$(...)`, `find -exec` and
`xargs`. The body of a `for` loop is judged once per value, so `for d in dist build; do rm -rf "$d"; done`
passes and the same loop with `../shared` in it does not. `$(pwd)`, `$(git rev-parse --show-toplevel)`,
`$(mktemp -d)` and `$(seq 3)` are worked out; any other `$(...)` in a target is F05.

Not looked at: `>`, `cp` and `mv` over a file outside the project, and a download saved to a file
that the same command then runs (`curl -o x.sh ... && bash x.sh`).

The project is `CLAUDE_PROJECT_DIR`, else the git repository the command runs in, else its
folder. A project that itself sits in the temp folder gets no delete protection from F02.

## Settings

- `SHELL_SAFETY=0` (or `off`) in the environment Claude Code runs in turns it off.
- `<project>/.claude/shell-safety.json`, every key optional:

```json
{
  "on": true,
  "allowPaths": ["~/scratch"],
  "extraSecrets": ["vault/"],
  "allowSecrets": ["src/secrets/"]
}
```

`allowPaths` are extra places deletes may touch. `extraSecrets` are more secret patterns
(regular expressions, rule ids S90 and up). `allowSecrets` is text never treated as a secret, for
a code folder named `secrets/`. Claude cannot change this file through the shell (C01). To stop
the file tools changing it too, add this to `.claude/settings.json`:

```json
{ "permissions": { "deny": ["Edit(.claude/shell-safety.json)", "Write(.claude/shell-safety.json)"] } }
```

## The file tools

The hook checks shell commands. Claude's Read tool can still open a secret file; stop that with
deny rules in `.claude/settings.json`:

```json
{ "permissions": { "deny": ["Read(./.env)", "Read(./.env.*)", "Read(~/.ssh/**)", "Read(~/.aws/**)"] } }
```

## What it cannot see

It sees only the command text. A script file, a Makefile target or an alias that deletes or reads
a secret inside it is not caught, and neither is a command that finds a secret without naming it
(`grep -r TOKEN .`). For hard isolation, use the Claude Code sandbox as well.

## Tests

```bash
python3 test_shell_safety.py
```

292 commands that must be blocked or allowed, the hook's JSON output, the off switches, and a
check that `shellparse.py` is the same as git-safety's copy.
