#!/usr/bin/env python3
"""git-safety: a PreToolUse hook that stops destructive git commands, skipped hooks and
unsigned commits, and git settings that run hidden programs.

Reads the hook payload on stdin, splits the shell command into the simple commands it
would run (see shellparse.py), and checks every `git` call against the rules below.
On a match it prints a deny decision whose reason names a safer way, or, when
GIT_SAFETY_ALLOW lets the command through, a note to the user. Otherwise it prints
nothing. Always exits 0.

Settings (environment of the Claude Code process, or `env` in settings.json):
  GIT_SAFETY_MODE   default | strict | off
                        strict also blocks commit, push, rebase, cherry-pick, revert,
                        am, and merge or pull into the default branch or on a
                        detached HEAD (for unattended agents).
  GIT_SAFETY_ALLOW  a regex; a git command it matches is let through, with a note to
                        the user. It is searched in the command as the block message
                        shows it: from `git` on, with the quotes normalised.
                        It never lets a hook or signing bypass through (see rules_extra.py).
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shellparse import ParseError, split_with_env  # noqa: E402
import rules_extra  # noqa: E402

# Global options that take a separate value: git -C dir, -c key=val, --git-dir path ...
GLOBAL_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path",
                     "--config-env", "--super-prefix", "--list-cmds"}

ASK = "If it is really needed, ask the user to run it."


def long_opt(arg: str, full: str, min_len: int = 3) -> bool:
    """True if `arg` is `full`, an unambiguous-looking prefix of it, or `full=value`."""
    name = arg.split("=", 1)[0]
    return name.startswith("--") and len(name) - 2 >= min_len and full.startswith(name)


def short_flags(args: list[str]) -> str:
    """All letters from short-option clusters (-fd -> 'fd'), up to `--`."""
    letters = ""
    for a in args:
        if a == "--":
            break
        if re.fullmatch(r"-[A-Za-z]+", a):
            letters += a[1:]
    return letters


def options(args: list[str]) -> list[str]:
    """Arguments before `--` that start with a dash."""
    out = []
    for a in args:
        if a == "--":
            break
        if a.startswith("-"):
            out.append(a)
    return out


def has_long(args: list[str], full: str, min_len: int = 3) -> bool:
    return any(long_opt(a, full, min_len) for a in options(args))


def split_git(argv: list[str]) -> tuple[list[str], str | None, list[str], str | None]:
    """git [global options] sub [args] -> (-c configs, sub, args, -C dir)."""
    configs: list[str] = []
    cdir = None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in GLOBAL_WITH_VALUE:
            if i + 1 < len(argv):
                if a == "-c":
                    configs.append(argv[i + 1])
                elif a == "-C":
                    cdir = argv[i + 1] if cdir is None else os.path.join(cdir, argv[i + 1])
            i += 2
            continue
        if a.startswith("-"):
            if a.startswith("-c") and len(a) > 2:
                configs.append(a[2:])
            i += 1
            continue
        return configs, a, argv[i + 1:], cdir
    return configs, None, [], cdir


# ---------------------------------------------------------------- default-mode rules

def rule_push(args: list[str]) -> str | None:
    flags = short_flags(args)
    if "f" in flags or has_long(args, "--force") or has_long(args, "--force-with-lease", 7):
        return ("force push rewrites history on the remote, and other people's commits can "
                "disappear. Push without force; if the branch really must be rewritten, ask the user to run it.")
    refspecs = [a for a in args if not a.startswith("-")][1:]
    if any(r.startswith("+") for r in refspecs):
        return "a `+` refspec is a force push and rewrites history on the remote. Push without the `+`. " + ASK
    if "d" in flags or has_long(args, "--delete") or any(r.startswith(":") and len(r) > 1 for r in refspecs):
        return "this deletes a branch or tag on the remote. " + ASK
    if has_long(args, "--mirror"):
        return "`--mirror` overwrites and deletes refs on the remote to match this clone. " + ASK
    if has_long(args, "--prune"):
        return "`--prune` deletes remote branches that do not exist here. " + ASK
    return None


def rule_reset(args: list[str]) -> str | None:
    for full in ("--hard", "--merge", "--keep"):
        if has_long(args, full, 1):
            return (f"`reset {full}` throws away uncommitted changes. Run `git stash` first, or use "
                    "`git reset --soft` / `--mixed` to keep the work.")
    return None


def rule_clean(args: list[str]) -> str | None:
    flags = short_flags(args)
    forced = "f" in flags or has_long(args, "--force")
    dry = "n" in flags or has_long(args, "--dry-run")
    if forced and not dry:
        return ("`git clean -f` deletes untracked files for good (they were never committed, so git "
                "cannot bring them back). Run `git clean -n` to list them and show the user.")
    return None


def rule_branch(args: list[str]) -> str | None:
    flags = short_flags(args)
    forced = "f" in flags or has_long(args, "--force")
    deleting = "d" in flags or has_long(args, "--delete")
    if "D" in flags or (deleting and forced):
        return ("`branch -D` deletes a branch even when its commits are not merged anywhere. Use "
                "`git branch -d`, which refuses to delete unmerged work.")
    return None


_CHECKOUT_VALUE_OPTS = {"-b", "-B", "--orphan", "--conflict", "--pathspec-from-file"}


def rule_checkout(args: list[str]) -> str | None:
    flags = short_flags(args)
    lost = ("overwrites changes in the working tree, and they cannot be recovered. "
            "Run `git stash` first, or `git diff` to show the user what would be lost.")
    if "f" in flags or has_long(args, "--force"):
        return "`checkout -f` " + lost
    if has_long(args, "--pathspec-from-file", 5):
        return "checking out paths " + lost
    if "--" in args:
        if args[args.index("--") + 1:]:
            return "`checkout -- <path>` " + lost
        return None
    creates = any(a in {"-b", "-B", "--orphan"} or a.startswith("--orphan=") for a in args)
    positional: list[str] = []
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        if a in _CHECKOUT_VALUE_OPTS:
            skip = True
            continue
        if not a.startswith("-"):
            positional.append(a)
    if "." in positional:
        return "`checkout .` " + lost
    if not creates and len(positional) >= 2:
        return "`checkout <ref> <path>` " + lost
    return None


def rule_switch(args: list[str]) -> str | None:
    if "f" in short_flags(args) or has_long(args, "--force") or has_long(args, "--discard-changes", 4):
        return ("discarding local changes while switching loses them for good. Run `git stash` "
                "first, then switch.")
    return None


def rule_restore(args: list[str]) -> str | None:
    flags = short_flags(args)
    staged = "S" in flags or has_long(args, "--staged", 2)
    worktree = "W" in flags or has_long(args, "--worktree", 1)
    if worktree or not staged:
        return ("`git restore` on the working tree discards uncommitted changes for good. "
                "`git restore --staged <path>` only unstages; run `git stash` first to keep the work.")
    return None


def rule_stash(args: list[str]) -> str | None:
    sub = next((a for a in args if not a.startswith("-")), None)
    if sub in {"drop", "clear"}:
        return (f"`stash {sub}` deletes stashed work. Show it with `git stash list` and "
                "`git stash show -p` and let the user decide.")
    return None


def rule_tag(args: list[str]) -> str | None:
    if "d" in short_flags(args) or has_long(args, "--delete"):
        return "deleting a tag can break releases that point at it. " + ASK
    return None


def rule_reflog(args: list[str]) -> str | None:
    sub = next((a for a in args if not a.startswith("-")), None)
    if sub in {"expire", "delete"}:
        return "the reflog is how lost commits get recovered; expiring or deleting it removes that. " + ASK
    return None


def rule_rewrite(_args: list[str]) -> str | None:
    return "this rewrites the whole history of the repository. " + ASK


def rule_update_ref(args: list[str]) -> str | None:
    if "d" in short_flags(args):
        return "`update-ref -d` deletes a ref with no safety checks. Use `git branch -d` instead."
    return None


def rule_worktree(args: list[str]) -> str | None:
    sub = next((a for a in args if not a.startswith("-")), None)
    if sub == "remove" and ("f" in short_flags(args) or has_long(args, "--force")):
        return "`worktree remove --force` deletes a worktree with uncommitted changes in it. Remove it without `--force`."
    return None


def rule_config(args: list[str]) -> str | None:
    words = [a for a in args if not a.startswith("-")]
    if words and words[0] == "set":
        words = words[1:]
    if len(words) >= 2 and words[0].lower().startswith("alias.") and words[1].lstrip().startswith("!"):
        return ALIAS_REASON
    return None


ALIAS_REASON = ("a git alias that starts with `!` runs a shell command under a git name, which hides "
                "what actually runs. Run the command directly instead.")

def rule_gc(args: list[str]) -> str | None:
    when = next((a.split("=", 1)[1] for a in args if a.startswith("--prune=")), "")
    if when.lower() in {"now", "all", "0"}:
        return ("`gc --prune=now` deletes at once the commits that could still be recovered. Run plain "
                "`git gc`, which keeps them for two weeks. " + ASK)
    return None


def rule_prune(args: list[str]) -> str | None:
    if "n" in short_flags(args) or has_long(args, "--dry-run"):
        return None
    return ("`git prune` deletes commits that could still be recovered. Run `git prune -n` to list them, "
            "or plain `git gc`. " + ASK)


def rule_read_tree(args: list[str]) -> str | None:
    if "u" in short_flags(args) and has_long(args, "--reset"):
        return "`read-tree --reset -u` overwrites the working tree like `reset --hard`. Run `git stash` first. " + ASK
    return None


def rule_rm(args: list[str]) -> str | None:
    if has_long(args, "--cached", 2) or "n" in short_flags(args) or has_long(args, "--dry-run", 2):
        return None
    paths = [a.strip("\"'") for a in args if not a.startswith("-")]
    if any(p in {".", "./", "*", "./*", ":/", ":/*", ":", ":/."} for p in paths):
        return "this deletes every tracked file in the folder. Name the files or folders to remove. " + ASK
    return None


GH_API_TARGET = re.compile(
    r"^(?:https://api\.github\.com)?/?repos/[^/]+/[^/]+(?:/git/refs/.+|/releases/\d+|)/?$", re.I)


def check_gh(argv: list[str]) -> str | None:
    """Deletes on GitHub: a repository, a release, a branch or a tag."""
    words, method, i = [], "", 1
    while i < len(argv):
        a = argv[i]
        if a in {"-X", "--method"} and i + 1 < len(argv):
            method = argv[i + 1]
            i += 1
        elif a.startswith("--method="):
            method = a.split("=", 1)[1]
        elif a.startswith("-X") and len(a) > 2:
            method = a[2:].lstrip("=")
        elif a in {"-R", "--repo", "-H", "--header", "-f", "-F", "--field", "--raw-field", "-q", "--jq", "--hostname"}:
            i += 1
        elif not a.startswith("-"):
            words.append(a)
        i += 1
    if "--help" in argv:
        return None
    if words[:2] == ["repo", "delete"]:
        return "this deletes a whole repository on GitHub, with its issues and pull requests. " + ASK
    if words[:2] == ["release", "delete"]:
        return "this deletes a published release that others may download or link to. " + ASK
    if words[:1] == ["api"] and method.upper() == "DELETE" and len(words) > 1 and GH_API_TARGET.match(words[1].split("?")[0]):
        return "this deletes a repository, release, branch or tag on GitHub. " + ASK
    return None


RULES = {
    "gc": rule_gc, "prune": rule_prune, "read-tree": rule_read_tree, "rm": rule_rm,
    "push": rule_push, "reset": rule_reset, "clean": rule_clean, "branch": rule_branch,
    "checkout": rule_checkout, "switch": rule_switch, "restore": rule_restore, "stash": rule_stash,
    "tag": rule_tag, "reflog": rule_reflog, "filter-branch": rule_rewrite, "filter-repo": rule_rewrite,
    "update-ref": rule_update_ref, "worktree": rule_worktree, "config": rule_config,
}

# ---------------------------------------------------------------- strict mode

STRICT_ALWAYS = {"commit", "push", "rebase", "cherry-pick", "revert", "am"}
STRICT_REASON = ("strict mode is on (GIT_SAFETY_MODE=strict): agents leave commits, pushes and "
                 "history changes to the user. Leave the change in the working tree and report it.")


def run_git(cwd: str, *args: str) -> str:
    try:
        out = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def default_branch(cwd: str) -> str:
    ref = run_git(cwd, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if ref:
        return ref.split("/", 1)[-1]
    for name in ("main", "master"):
        if run_git(cwd, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}"):
            return name
    return "main"


def strict_check(sub: str, cwd: str) -> str | None:
    if sub in STRICT_ALWAYS:
        return STRICT_REASON
    if sub in {"merge", "pull"}:
        current = run_git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
        if not current or current == default_branch(cwd):
            return STRICT_REASON
    return None


# ---------------------------------------------------------------- entry points

def _config_env(argv: list[str]) -> list[str]:
    out = []
    for i, a in enumerate(argv[1:], start=1):
        if not a.startswith("-"):
            break
        if a == "--config-env" and i + 1 < len(argv):
            out.append(argv[i + 1])
        elif a.startswith("--config-env="):
            out.append(a.split("=", 1)[1])
    return out


def check_git(argv: list[str], mode: str, cwd: str,
              env: dict[str, str] | None = None) -> tuple[str, str] | None:
    """(group, reason) for the first rule this git call breaks, or None.
    Groups: bypass (never allow-listed), hidden, destroy, strict."""
    env = env or {}
    configs, sub, args, cdir = split_git(argv)
    reason = rules_extra.bypass_env(env) or rules_extra.bypass_git(sub or "", args, configs)
    if reason:
        return "bypass", f"{reason} {rules_extra.BYPASS_TAIL}"
    reason = rules_extra.hidden_env(env) or rules_extra.hidden_git(sub or "", args, configs, _config_env(argv))
    if reason:
        return "hidden", f"{reason} {rules_extra.HIDDEN_TAIL}"
    for conf in configs:
        key, _, value = conf.partition("=")
        if key.lower().startswith("alias.") and value.lstrip().startswith("!"):
            return "destroy", ALIAS_REASON
    if sub is None or "--help" in args:
        return None
    if mode == "strict":
        where = os.path.join(cwd, cdir) if cdir else cwd
        reason = strict_check(sub, where)
        if reason:
            return "strict", reason
    rule = RULES.get(sub)
    reason = rule(args) if rule else None
    return ("destroy", reason) if reason else None


def evaluate(command: str, mode: str = "default", allow: str = "", cwd: str = ".") -> tuple[str, str]:
    """('deny', reason) | ('allow-listed', note) | ('ok', '')."""
    if mode == "off" or not command.strip():
        return "ok", ""
    try:
        commands = split_with_env(command)
    except ParseError:
        if re.search(r"\bgit\b|\.git/hooks|\.husky|no-verify|hookspath|gpgsign", command, re.I):
            return "deny", ("git-safety could not parse this command (unbalanced quotes?). "
                            "Rewrite it as plain separate commands.")
        return "ok", ""
    for env, argv in commands:
        if not argv:
            continue
        if os.path.basename(argv[0]) == "gh":
            reason = check_gh(argv)
            found = ("destroy", reason) if reason else None
        elif os.path.basename(argv[0]) != "git":
            reason = rules_extra.bypass_file(argv)
            if reason:
                return "deny", f"git-safety blocked `{shlex.join(argv)}`: {reason} {rules_extra.BYPASS_TAIL}"
            continue
        else:
            found = check_git(argv, mode, cwd, env)
        if not found:
            continue
        group, reason = found
        shown = shlex.join(argv)
        if allow and group != "bypass":
            try:
                if re.search(allow, shown):
                    return "allow-listed", f"git-safety: `{shown}` allowed by GIT_SAFETY_ALLOW."
            except re.error:
                pass
        return "deny", f"git-safety blocked `{shown}`: {reason}"
    return "ok", ""


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0
    if not isinstance(payload, dict):
        return 0
    tool_input = payload.get("tool_input") or {}
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return 0
    mode = os.environ.get("GIT_SAFETY_MODE", "default").strip().lower() or "default"
    allow = os.environ.get("GIT_SAFETY_ALLOW", "")
    cwd = payload.get("cwd") or os.getcwd()
    try:
        verdict, text = evaluate(command, mode, allow, cwd)
    except Exception as exc:  # a bug here must not stop all work: let it through, say why
        print(f"git-safety: internal error, command not checked: {exc}", file=sys.stderr)
        return 0
    event = payload.get("hook_event_name") or "PreToolUse"
    if verdict == "deny":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": event,
            "permissionDecision": "deny",
            "permissionDecisionReason": text,
        }}))
    elif verdict == "allow-listed":
        print(json.dumps({"systemMessage": text}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
