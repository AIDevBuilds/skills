#!/usr/bin/env python3
"""shell-safety: a PreToolUse hook that stops shell commands which read credentials, delete
outside the project or inside its .git folder, change permissions or owners of whole folders
outside it, write to disks, or run a downloaded script. It does not look at `>`, `cp` or `mv`
over a file outside the project, only over git's own files in .git.

Reads the hook payload on stdin. Secrets and download-to-shell are matched in the command text,
so interpreter one-liners and `bash -c "$(curl ...)"` are caught. Deletes are judged on the parsed
command (see shellparse.py): every target path is resolved (cd, ~, $VARS, .., globs) and must lie
inside the project or the system temp folder. On a match it prints a deny decision whose reason
names the rule and a safer way; otherwise it prints nothing. Always exits 0.

Settings:
  SHELL_SAFETY=0 (or off, no, false)   turn the hook off.
  <project>/.claude/shell-safety.json, all keys optional:
    {"on": true,
     "allowPaths": ["~/scratch"],           extra places deletes may touch
     "extraSecrets": ["my-tokens/"],        extra secret patterns (regex)
     "allowSecrets": ["src/secrets/"]}      text never treated as a secret (regex)
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shellparse import FOUND, INPUT, ParseError, exec_commands, split_with_env  # noqa: E402
import rules_secrets  # noqa: E402
from findgit import reaches_git, removals  # noqa: E402

CONFIG = ".claude/shell-safety.json"
ASK = "If it is really needed, ask the user to run it."
GLOB = re.compile(r"[*?\[]")
VAR = re.compile(r"\$(?:\{([A-Za-z_]\w*)(?:(:?[-?=+])([^}]*))?\}|([A-Za-z_]\w*))")
RISKY_WORDS = re.compile(r"\b(?:rm|unlink|shred|find|dd|mkfs\S*|rsync|chmod|chown|chgrp|wipefs|"
                         r"diskutil|curl|wget|mv|truncate)\b")

FETCHERS = r"(?:curl|wget|fetch|http|aria2c)"
INTERPRETERS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "python", "python3", "node",
                "perl", "ruby", "php", "pwsh", "deno", "bun"}
FETCH = re.compile(rf"\b{FETCHERS}\b")
RUNS_AS = re.compile(r"\s*(?:sudo\s+(?:-\S+\s+)*)?(?:env\s+(?:\S+=\S*\s+)*)?")
RUNS_TEXT = re.compile(r"\b(?:(?:ba|z|da|k)?sh\s+(?:-\S+\s+)*-\w*c|eval|ssh|su)\b")
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
# A shell, an interpreter, `eval` or `source` reading a download through <(...), $(...) or backticks.
SUBST_FETCH = re.compile(
    rf"(?:\b(?:ba|z|da|k)?sh\b|\bsource\b|(?:^|[;&|(]\s*)\.\s|\beval\b|\bpython3?\b|\bnode\b|\bperl\b|\bruby\b)"
    rf"[^;&|\n]*(?:<\(|\$\(|`)\s*(?:\S+\s+)*?{FETCHERS}\b")
DEVICE_REDIRECT = re.compile(r">\s*/dev/(?!null\b|stdout\b|stderr\b|tty\b|fd/)(?:r?disk|sd|hd|nvme|mmcblk|xvd|vd)")
# Files git cannot do without. Others in .git (hooks, config, info/exclude) are edited on purpose.
GIT_CORE = {"HEAD", "index", "packed-refs", "refs", "objects", "logs"}
GIT_CORE_REDIRECT = re.compile(
    r">\|?\s*['\"]?(?:[^\s;&|'\"]*/)?\.git/(?:(?:HEAD|index|packed-refs)(?=[\s;&|)'\"]|$)|(?:refs|objects|logs)/)")
# Substitutions whose result is known: $(pwd), $(git rev-parse --show-toplevel), $(mktemp -d), $(seq 3).
KNOWN_OUTPUT = re.compile(
    r"\$\(\s*(?:(pwd(?:\s+-[LP])?)|(git\s+rev-parse\s+--show-toplevel)|"
    r"(mktemp(?:\s+-[dqu]+|\s+-t\s+[\w.\-]+)*(?:\s+(/[\w./\-]+))?)|(seq(?:\s+\d+)+))\s*\)")
POSITIONAL = re.compile(r"\$(?:[0-9@*]|\{[0-9@*]\})")
DISK_TOOLS = {"wipefs", "fdisk", "sfdisk", "gdisk", "parted", "newfs", "mke2fs"}
DISKUTIL_VERBS = {"erasedisk", "erasevolume", "partitiondisk", "zerodisk", "randomdisk",
                  "secureerase", "reformat", "erase"}
READERS = {"cat", "head", "tail", "less", "more", "grep", "rg", "jq", "ls", "stat", "wc", "file",
           "diff", "bat", "view"}


class Unknown(ValueError):
    """A path that cannot be worked out from the command (an unset variable, an unknown cd)."""


@dataclass
class Context:
    cwd: str
    project: str
    home: str
    temps: list[str]
    allow_paths: list[str] = field(default_factory=list)
    environ: dict[str, str] = field(default_factory=dict)
    here: str | None = None  # the folder after the `cd`s so far; None when it cannot be worked out

    def __post_init__(self):
        # Compare like with like: /tmp, /home and /var are symlinks on macOS.
        self.cwd, self.project, self.home = (os.path.realpath(p) for p in (self.cwd, self.project, self.home))
        self.here = self.cwd
        self.temps = [os.path.realpath(p) for p in self.temps]
        self.allow_paths = [os.path.realpath(p) for p in self.allow_paths]


def real(path: str) -> str:
    """Absolute path with symlinked parents resolved, the last part kept (rm removes a link)."""
    path = os.path.normpath(path)
    parent, name = os.path.split(path)
    parent = os.path.realpath(parent) if parent else parent
    return os.path.join(parent, name) if name else parent


def inside(path: str, root: str, strict: bool = True) -> bool:
    if not strict and path == root:
        return True
    return path.startswith(root.rstrip(os.sep) + os.sep)


def expand(arg: str, ctx: Context, env: dict[str, str], depth: int = 0) -> str:
    """Expand ~ and $VARS the way the shell would, or raise Unknown."""
    def output(match: re.Match) -> str:
        if match[1]:
            if ctx.here is None:
                raise Unknown("the current folder (after a `cd` to a path that cannot be worked out)")
            return ctx.here
        if match[2]:
            return ctx.project
        return (match[4] or os.path.join(ctx.temps[0], "tmp.new")) if match[3] else "1"

    arg = KNOWN_OUTPUT.sub(output, arg)
    if "$(" in arg or "`" in arg:
        raise Unknown(f"`{arg}` is only known when the command runs")
    if arg == "~" or arg.startswith("~/"):
        arg = ctx.home + arg[1:]
    elif arg.startswith("~"):
        raise Unknown(f"`{arg.split('/')[0]}` (another user's home)")

    if POSITIONAL.search(arg):
        if "@" not in env:
            raise Unknown(f"`{arg}` is an argument of a function or script")
        arg = POSITIONAL.sub(lambda _: env["@"], arg)

    def value(match: re.Match) -> str:
        name = match.group(1) or match.group(4)
        op, word = match.group(2), match.group(3)
        known = env.get(name)
        if known is None:
            known = ctx.environ.get(name)
        if name == "PWD":
            known = ctx.here
        if name == "HOME":
            known = ctx.home
        if op and op.endswith("-") and not known:
            return word or ""
        if not known:
            raise Unknown(f"`${name}` is not set in this command, so the path may be empty")
        if depth < 5 and ("$" in known or "`" in known or known.startswith("~")):
            return expand(known, ctx, env, depth + 1)  # OUT=$HOME/x; rm "$OUT"
        return known

    return VAR.sub(value, arg)


def target(arg: str, ctx: Context, env: dict[str, str], cwd: str | None) -> tuple[str, bool]:
    """(resolved path or glob base, whether it was a glob)."""
    text = expand(arg, ctx, env)
    if not text:
        raise Unknown("an empty path")
    if INPUT in text:
        raise Unknown("the path comes from the input")
    glob = bool(GLOB.search(text))
    if glob:
        text = text[:GLOB.search(text).start()]
        text = text[:text.rfind("/") + 1] if "/" in text else ""
    if not os.path.isabs(text):
        if cwd is None:
            raise Unknown("the folder it runs in (after a `cd` to a path that cannot be worked out)")
        text = os.path.join(cwd, text)
    if glob or text.endswith("/"):
        return os.path.realpath(text or "/"), glob  # the folder's contents: follow a link
    return real(text or "/"), glob


def place(path: str, glob: bool, ctx: Context) -> str | None:
    """None when deleting `path` (or everything a glob in it matches) is fine, else why not."""
    project = ctx.project
    full = os.path.realpath(path)
    if full in ("/", ctx.home) or inside(ctx.home, full) or path in ("/", ctx.home):
        return "F01", "it is the root folder or your home folder"
    git_dir = os.path.join(project, ".git")
    if inside(path, git_dir, strict=False) and not path.endswith(".lock"):
        return "F04", "it is in the repository's .git folder, which holds all unpushed history"
    if path == project or inside(project, path):
        if glob and path == project:
            return None  # a pattern in the project root (*.log); `*` alone is checked by the caller
        return "F03", "it is the project folder itself or a folder above it"
    if inside(path, project):
        return None
    for root in ctx.temps:
        if inside(path, root) or (glob and path == root):
            return None
    for root in ctx.allow_paths:
        if inside(path, root, strict=False):
            return None
    return "F02", "it is outside the project and the temp folder"


def has_git(ctx: Context) -> bool:
    return os.path.lexists(os.path.join(ctx.project, ".git")) or not os.path.isdir(ctx.project)


def braces(arg: str) -> list[str]:
    """`{a,b}/c` as the shell reads it: a/c and b/c."""
    m = re.search(r"(?<!\$)\{([^{}]*,[^{}]*)\}", arg)
    if not m:
        return [arg]
    return [x for part in m[1].split(",") for x in braces(arg[:m.start()] + part + arg[m.end():])][:64]


def matches_git(pattern: str) -> bool:
    """Does the first part of the pattern that holds a wildcard match `.git`? `*` skips dot files."""
    part = next(p for p in pattern.split("/") if GLOB.search(p))
    return part.startswith((".", "[")) and fnmatch.fnmatchcase(".git", part.replace("[^", "[!"))


def judge_paths(argv: list[str], args: list[str], ctx: Context, env: dict[str, str],
                cwd: str | None, rule_hint: str) -> tuple[str, str] | None:
    words = []
    for arg in (one for a in args for one in braces(a)):
        try:
            words += braces(expand(arg, ctx, env))  # for x in {a,b}; do rm "$x"
        except Unknown:
            words.append(arg)
    for arg in words:
        if INPUT in arg:
            return "F06", FROM_INPUT
        if FOUND in arg:
            continue  # a file find passes: rule_find checks where find starts
        try:
            path, glob = target(arg, ctx, env, cwd)
        except Unknown as exc:
            return "F05", f"its target cannot be checked: {exc}. Write the path out in full."
        bare = expand(arg, ctx, env).rstrip("/").rsplit("/", 1)[-1]
        if glob and bare in {"*", ".*", "*.*"} and path == ctx.project:
            return "F03", f"`{arg}` would delete everything in the project. Name what to delete."
        if bare in {".*", "..*"}:
            return "F03", f"`{arg}` can match `..` in some shells. Name the files."
        found = place(path, glob, ctx)
        if glob and not found and path == ctx.project and has_git(ctx) and matches_git(expand(arg, ctx, env)):
            found = "F04", "it matches the repository's .git folder, which holds all unpushed history"
        if found:
            rule, why = found
            return rule, f"{rule_hint} `{arg}` ({path}): {why}. {ASK}"
    return None


FROM_INPUT = ("the files to delete come from the input, so they cannot be checked. "
              "Use `find <folder> ... -exec rm -rf {} +`, which names the folder.")


def positional(args: list[str]) -> list[str]:
    out, done = [], False
    for a in args:
        if done or not a.startswith("-") or a == "-":
            out.append(a)
        elif a == "--":
            done = True
    return out


def rule_rm(argv: list[str], ctx, env, cwd, command: str):
    targets = positional(argv[1:])
    if not targets:
        if "xargs" in command:
            return "F06", FROM_INPUT
        return None
    return judge_paths(argv, targets, ctx, env, cwd, "it deletes")


def rule_find(argv: list[str], ctx, env, cwd, command: str):
    args = argv[1:]
    if "-delete" not in args and not any(removals(cmd) for cmd in exec_commands(args)):
        return None
    starts = []
    for a in args:
        if a.startswith("-") or a in {"(", "!", "\\("}:
            break
        starts.append(a)
    for start in starts or ["."]:
        try:
            path, _ = target(start, ctx, env, cwd)
        except Unknown as exc:
            return "F05", f"its start folder cannot be checked: {exc}. Write the path out in full."
        git_dir = os.path.join(ctx.project, ".git")
        if (path == ctx.project and has_git(ctx)
                and reaches_git(args, start, os.path.relpath(git_dir, path))):
            return "F04", (f"it also deletes in the repository's .git folder, which holds all unpushed history. "
                           f"Add `-not -path '*/.git/*' -not -name .git` before the action, or name a folder below `{start}`.")
        if path == ctx.project or any(path == r for r in ctx.temps + ctx.allow_paths):
            continue  # the project, a temp folder or an allowed one: its contents may go
        found = place(path, False, ctx)
        if found:
            rule, why = found
            return rule, f"it deletes files under `{start}` ({path}): {why}. {ASK}"
    return None


def rule_rsync(argv: list[str], ctx, env, cwd, command: str):
    opts = [a for a in argv[1:] if a.startswith("--")]
    if not any(o.startswith("--delete") or o.startswith("--remove-source") for o in opts):
        return None
    pos = positional(argv[1:])
    if len(pos) < 2:
        return None
    dest = pos[-1]
    if re.match(r"^[^/]*:", dest):
        return "F07", f"`rsync --delete` to a remote folder ({dest}) cannot be checked. {ASK}"
    found = judge_paths(argv, [dest], ctx, env, cwd, "`rsync --delete` removes files in")
    return found


def rule_owner(argv: list[str], ctx, env, cwd, command: str):
    if not any(re.fullmatch(r"-[A-Za-z]*R[A-Za-z]*", a) or a == "--recursive" for a in argv[1:]):
        return None
    pos = positional(argv[1:])[1:]  # the first is the mode or owner
    return judge_paths(argv, pos, ctx, env, cwd, f"`{argv[0]} -R` changes everything in")


def rule_dd(argv: list[str], ctx, env, cwd, command: str):
    for a in argv[1:]:
        if a.startswith("of=/dev/") and a[3:] not in {"/dev/null", "/dev/stdout", "/dev/stderr"}:
            return "F08", f"`dd {a}` writes straight to a device and can wipe a disk. {ASK}"
    return None


def rule_disk(argv: list[str], ctx, env, cwd, command: str):
    name = os.path.basename(argv[0])
    if name.startswith("mkfs") or name in DISK_TOOLS:
        return "F08", f"`{name}` formats or repartitions a disk. {ASK}"
    if name == "diskutil" and len(argv) > 1 and argv[1].lower() in DISKUTIL_VERBS:
        return "F08", f"`diskutil {argv[1]}` erases or repartitions a disk. {ASK}"
    return None


def rule_git_files(argv: list[str], ctx, env, cwd, command: str):
    """mv takes files away; mv, cp, ln, install, tee and truncate can overwrite them."""
    name, pos = os.path.basename(argv[0]), positional(argv[1:])
    git_dir = os.path.join(ctx.project, ".git")
    for i, arg in enumerate(pos):
        last = i == len(pos) - 1
        if not last and name in {"cp", "ln", "install"}:
            continue  # read, not changed
        try:
            path, glob = target(arg, ctx, env, cwd)
            matched = glob and path == ctx.project and matches_git(expand(arg, ctx, env))
        except Unknown:
            continue
        core = inside(path, git_dir) and os.path.relpath(path, git_dir).split(os.sep)[0] in GIT_CORE
        if core or (name == "mv" and not last and (path == git_dir or matched)):
            return "F04", (f"it moves or overwrites `{arg}`, part of the repository's .git folder, which holds "
                           f"all unpushed history. {ASK}")
    return None


RULES = {"rm": rule_rm, "unlink": rule_rm, "shred": rule_rm, "find": rule_find,
         "rsync": rule_rsync, "chmod": rule_owner, "chown": rule_owner, "chgrp": rule_owner,
         "dd": rule_dd, "diskutil": rule_disk,
         **dict.fromkeys(("mv", "cp", "ln", "install", "tee", "truncate"), rule_git_files)}


def _reads_code_from_stdin(rest: list[str]) -> bool:
    for a in rest:
        if a in {"-m", "-c", "-e", "--eval"} or (not a.startswith("-") and a != "-"):
            return False
        if a in {"-s", "-"}:
            return True
    return True


def check_download(command: str) -> str | None:
    """The program that runs a download unread. Quoted text is only text (a URL with `&` in it, a
    commit message), unless a shell or `eval` reads it: `bash -c "curl ... | sh"`."""
    plain = QUOTED.sub(lambda m: re.sub(r"[|;&\n]", "_", m[0]), command)
    for text in [plain] + ([command] if RUNS_TEXT.search(command) else []):
        text = re.sub(r"\d*>&\d|&>|\|&", lambda m: "|" if m[0] == "|&" else " ", text)
        for pipeline in re.split(r"\|\||[;&\n]", text):
            fetch = FETCH.search(pipeline)
            if not fetch:
                continue
            for stage in pipeline[fetch.end():].split("|")[1:]:
                words = stage[RUNS_AS.match(stage).end():].rstrip(" )}\"'`").split()
                if words and os.path.basename(words[0]) in INTERPRETERS and _reads_code_from_stdin(words[1:]):
                    return os.path.basename(words[0])
    return "a shell" if SUBST_FETCH.search(command) else None


CONFIG_REDIRECT = re.compile(r">\s*['\"]?[^\s;&|'\"]*shell-safety\.json")


def check_config_write(argv: list[str]) -> bool:
    joined = " ".join(argv)
    return "shell-safety.json" in joined and os.path.basename(argv[0]) not in READERS


def evaluate(command: str, ctx: Context, config: dict | None = None) -> str | None:
    """The deny reason, or None to let the command run."""
    config = config or {}
    if not command.strip():
        return None
    found = rules_secrets.check(command, config.get("extraSecrets"), config.get("allowSecrets"))
    if found:
        rule, label = found
        return f"shell-safety [{rule}]: this command names {label}. {rules_secrets.ADVICE}"
    prog = check_download(command)
    if prog:
        return (f"shell-safety [D01]: this runs a downloaded script straight in {prog}, unread. "
                "Download it to a file, show the user what it does, and run it only if they agree.")
    if CONFIG_REDIRECT.search(command):
        return (f"shell-safety [C01]: this writes to {CONFIG}, which only the user should edit. "
                "Ask them to make the change.")
    if GIT_CORE_REDIRECT.search(command):
        return ("shell-safety [F04]: this overwrites a file in the repository's .git folder, which holds "
                f"all unpushed history. {ASK}")
    if DEVICE_REDIRECT.search(command):
        return f"shell-safety [F08]: this writes straight to a disk device. {ASK}"
    try:
        commands = split_with_env(command)
    except ParseError:
        if RISKY_WORDS.search(command):
            return ("shell-safety [P01]: this command could not be parsed (unbalanced quotes?), "
                    "so its targets cannot be checked. Rewrite it as plain separate commands.")
        return None
    cwd: str | None = ctx.cwd
    ctx.here = cwd
    for env, argv in commands:
        if not argv:
            continue
        name = os.path.basename(argv[0])
        if name == "cd":
            dest = [a for a in argv[1:] if a != "--"]
            try:
                cwd = target(dest[0], ctx, env, cwd)[0] if dest else ctx.home
                if dest and dest[0] == "-":
                    cwd = None
            except Unknown:
                cwd = None
            ctx.here = cwd
            continue
        if check_config_write(argv):
            return (f"shell-safety [C01]: `{shlex.join(argv)}` changes {CONFIG}, which only the "
                    "user should edit. Ask them to make the change.")
        rule = RULES.get(name) or (rule_disk if name.startswith("mkfs") or name in DISK_TOOLS else None)
        if not rule:
            continue
        found = rule(argv, ctx, env, cwd, command)
        if found:
            rule_id, why = found
            return f"shell-safety [{rule_id}] blocked `{shlex.join(argv)}`: {why}"
    return None


def project_root(cwd: str) -> str:
    env_root = os.environ.get("CLAUDE_PROJECT_DIR")
    if env_root and os.path.isdir(env_root):
        return os.path.realpath(env_root)
    try:
        out = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return os.path.realpath(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return os.path.realpath(cwd)


def temp_roots() -> list[str]:
    roots = {tempfile.gettempdir(), "/tmp", "/var/tmp", os.environ.get("TMPDIR") or "/tmp"}
    return sorted({os.path.realpath(r) for r in roots if r})


def load_config(project: str) -> dict:
    try:
        with open(os.path.join(project, CONFIG), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def main() -> int:
    if os.environ.get("SHELL_SAFETY", "").strip().lower() in {"0", "off", "false", "no"}:
        return 0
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
    try:
        cwd = os.path.realpath(payload.get("cwd") or os.getcwd())
        project = project_root(cwd)
        config = load_config(project)
        if config.get("on") is False:
            return 0
        home = os.path.realpath(os.path.expanduser("~"))
        allow = []
        for p in config.get("allowPaths") or []:
            if isinstance(p, str) and p.strip():
                p = home + p[1:] if p.startswith("~") else p
                allow.append(real(p if os.path.isabs(p) else os.path.join(project, p)))
        ctx = Context(cwd=cwd, project=project, home=home, temps=temp_roots(),
                      allow_paths=allow, environ=dict(os.environ))
        reason = evaluate(command, ctx, config)
    except Exception as exc:  # a bug here must not stop all work: let it through, say why
        print(f"shell-safety: internal error, command not checked: {exc}", file=sys.stderr)
        return 0
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": payload.get("hook_event_name") or "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
