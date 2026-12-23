"""Two rule groups for git-safety beyond "destroy":

bypass  Skipping the repo's hooks or commit signing. On in every mode but `off`; GIT_SAFETY_ALLOW cannot let
        these through, so an allow pattern written for one push cannot open this by accident.
        The user runs such a command in their own terminal when they really mean it.
hidden  Git settings that make git run another program (the same trick as a `!` alias). Common
        safe values pass, so `GIT_EDITOR=true`, `GIT_PAGER=cat` or `ssh -i key` still work.

Each check takes the parsed pieces of one command and returns a reason, or None.
"""

from __future__ import annotations

import os
import re
import shlex

# ---------------------------------------------------------------- shared helpers

FALSE = {"false", "no", "off", "0", ""}
META = re.compile(r"[;&|`$<>()\n]")


def _long(arg: str, full: str, min_len: int) -> bool:
    name = arg.split("=", 1)[0]
    return name.startswith("--") and len(name) - 2 >= min_len and full.startswith(name)


def _opts(args: list[str]) -> list[str]:
    out = []
    for a in args:
        if a == "--":
            break
        if a.startswith("-"):
            out.append(a)
    return out


def _short_letters(args: list[str]) -> str:
    """Letters of short-option clusters, skipping the value glued to -m/-F (-amfix -> 'a')."""
    letters = ""
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        if a == "--":
            break
        if re.fullmatch(r"-[A-Za-z][A-Za-z0-9]*", a):
            for i, ch in enumerate(a[1:]):
                if ch in "mFcCt":  # options that take a value: the rest of the word is the value
                    if i == len(a) - 2:
                        skip = True
                    break
                letters += ch
        elif a in {"-m", "-F", "-c", "-C", "-t"}:
            skip = True
    return letters


def _program(value: str) -> str:
    """Base name of the program a setting would run ('' if none)."""
    try:
        words = shlex.split(value)
    except ValueError:
        return "?"
    return os.path.basename(words[0]) if words else ""


# ---------------------------------------------------------------- bypass: hooks and signing

BYPASS_TAIL = ("Hooks and commit signing are required here. Fix what the hook reported and "
               "commit again; if the user really wants to skip them, they run the command "
               "themselves.")
VERIFY_SUBS = {"commit", "merge", "push", "am", "rebase", "pull"}
SIGN_SUBS = {"commit", "merge", "rebase", "cherry-pick", "revert", "am", "tag", "pull"}
SIGN_KEYS = {"commit.gpgsign", "tag.gpgsign"}
SIGN_TOOL_KEYS = {"gpg.format", "gpg.program", "gpg.openpgp.program", "gpg.ssh.program",
                  "gpg.x509.program"}
HOOK_ENV = {"HUSKY": FALSE, "HUSKY_SKIP_HOOKS": None, "SKIP": None,
            "PRE_COMMIT_ALLOW_NO_CONFIG": None, "LEFTHOOK": FALSE, "LEFTHOOK_EXCLUDE": None}


def _config_bypass(key: str, value: str | None, unset: bool) -> str | None:
    key = key.lower()
    if key == "core.hookspath":
        return "changing `core.hooksPath` points git away from the repo's hooks, so they never run."
    if key in SIGN_KEYS and (unset or (value is not None and value.strip().lower() in FALSE)):
        return f"turning off `{key}` makes commits or tags unsigned."
    if key in SIGN_TOOL_KEYS and (unset or value is not None):
        return f"changing `{key}` changes how commits are signed, or stops them being signed."
    return None


def _env_configs(env: dict[str, str]) -> list[tuple[str, str]]:
    """Settings passed as GIT_CONFIG_KEY_n / GIT_CONFIG_VALUE_n."""
    out = []
    for k in env:
        if re.fullmatch(r"GIT_CONFIG_KEY_\d+", k):
            out.append((env[k], env.get(f"GIT_CONFIG_VALUE_{k.rsplit('_', 1)[1]}", "")))
    return out


def bypass_env(env: dict[str, str]) -> str | None:
    for name, off_values in HOOK_ENV.items():
        if name in env:
            value = env[name].strip().lower()
            if off_values is None and value or off_values is not None and value in off_values:
                return f"`{name}={env[name]}` switches off the repo's git hooks."
    for key, value in _env_configs(env):
        reason = _config_bypass(key, value, False)
        if reason:
            return reason
    return None


def bypass_git(sub: str, args: list[str], configs: list[str]) -> str | None:
    for conf in configs:
        key, eq, value = conf.partition("=")
        reason = _config_bypass(key, value if eq else "true", False)
        if reason:
            return reason
    opts = _opts(args)
    if sub in VERIFY_SUBS and any(_long(a, "--no-verify", 4) for a in opts):
        return "`--no-verify` skips the repo's git hooks."
    if sub == "commit" and "n" in _short_letters(args):
        return "`commit -n` is `--no-verify`: it skips the repo's git hooks."
    if sub in SIGN_SUBS and any(_long(a, "--no-gpg-sign", 6) for a in opts):
        return "`--no-gpg-sign` makes the commit or tag unsigned."
    if sub == "config":
        return _git_config_write(args, _config_bypass)
    return None


def _git_config_write(args: list[str], judge) -> str | None:
    """Apply `judge(key, value, unset)` to what `git config ...` would write."""
    words = [a for a in args if not a.startswith("-")]
    flags = [a for a in args if a.startswith("-")]
    unset = any(f in {"--unset", "--unset-all"} for f in flags) or (words[:1] == ["unset"])
    if words and words[0] in {"set", "unset"}:
        words = words[1:]
    if any(f in {"--get", "--get-all", "--get-regexp", "--list", "-l"} for f in flags) or (args[:1] == ["get"]):
        return None
    if not words:
        return None
    if unset:
        return judge(words[0], None, True)
    if len(words) >= 2:
        return judge(words[0], words[1], False)
    return None  # `git config key` alone only reads


HOOK_PATHS = re.compile(r"(^|/)\.git/hooks(/|$)|(^|/)\.husky(/|$)|(^|/)\.git/config$")
FILE_TOOLS = {"rm", "unlink", "mv", "chmod", "truncate", "shred"}


def _chmod_keeps_exec(args: list[str]) -> bool:
    """True when the mode only adds permissions or keeps the owner's execute bit."""
    modes = [a for a in args if re.fullmatch(r"[0-7]{3,4}|[ugoa]*[-+=][rwxXst]*(,[ugoa]*[-+=][rwxXst]*)*|-[rwxXst]+", a)]
    if not modes:
        return True
    mode = modes[0]
    if mode.isdigit():
        return int(mode[-3]) % 2 == 1
    for clause in mode.split(","):
        found = re.fullmatch(r"([ugoa]*)([-+=])([rwxXst]*)", clause)
        if not found:
            continue
        who, op, perms = found.groups()
        if who and not set(who) & {"u", "a"}:
            continue
        if op == "-" and set(perms) & {"x", "X"} or op == "=" and not set(perms) & {"x", "X"}:
            return False
    return True


def bypass_file(argv: list[str]) -> str | None:
    tool = os.path.basename(argv[0])
    if tool not in FILE_TOOLS:
        return None
    if tool == "chmod" and _chmod_keeps_exec(argv[1:]):
        return None
    for a in argv[1:]:
        if not a.startswith("-") and HOOK_PATHS.search(a):
            return f"`{os.path.basename(argv[0])}` on `{a}` disables or changes the repo's git hooks."
    return None


# ---------------------------------------------------------------- hidden: settings that run a program

PAGERS = {"cat", "less", "more", "most", "delta", "diff-so-fancy", "bat", "true"}
EDITORS = {"true", ":", "cat", "vi", "vim", "nvim", "nano", "emacs", "emacsclient", "code",
           "code-insiders", "subl", "mate", "micro", "hx", "zed", "cursor"}
CREDENTIAL = {"store", "cache", "osxkeychain", "manager", "manager-core", "libsecret", "wincred",
              "gh", "git-credential-manager", "git-credential-manager-core",
              "git-credential-osxkeychain", "git-credential-libsecret"}
SAFE_PROGRAM = {
    "core.sshcommand": {"ssh"}, "core.pager": PAGERS, "core.editor": EDITORS,
    "sequence.editor": EDITORS, "core.askpass": set(), "diff.external": set(),
    "core.gitproxy": set(), "interactive.difffilter": {"delta", "diff-so-fancy", "cat"},
    "uploadpack.packobjectshook": set(),
}
PATTERN_KEYS = [  # (regex on the key, safe programs)
    (re.compile(r"^pager\.[^.]+$"), PAGERS),
    (re.compile(r"^diff\.[^.]+\.command$"), set()),
    (re.compile(r"^merge\.[^.]+\.driver$"), set()),
    (re.compile(r"^filter\.[^.]+\.(clean|smudge|process)$"), {"git-lfs"}),
]
HIDDEN_ENV = {"GIT_SSH_COMMAND": {"ssh"}, "GIT_SSH": {"ssh", "plink", "tortoiseplink"},
              "GIT_PAGER": PAGERS, "GIT_EDITOR": EDITORS, "GIT_SEQUENCE_EDITOR": EDITORS,
              "GIT_EXTERNAL_DIFF": set(), "GIT_ASKPASS": set(), "GIT_PROXY_COMMAND": set()}
HIDDEN_TAIL = "Run the program directly instead, so it is visible what runs."


def _unsafe(value: str, safe: set[str]) -> bool:
    if META.search(value):
        return True
    program = _program(value)
    return program not in safe and program != ""


def _config_hidden(key: str, value: str | None, unset: bool) -> str | None:
    if unset or value is None:
        return None
    key = key.lower()
    if key == "credential.helper" or re.fullmatch(r"credential\..+\.helper", key):
        if value.startswith("!"):
            if _program(value[1:]) in CREDENTIAL and not META.search(value[1:].replace("$@", "")):
                return None
            return f"`{key}={value}` runs a shell command each time git needs a password."
        return None if _program(value) in CREDENTIAL or value == "" else (
            f"`{key}={value}` runs a program each time git needs a password.")
    if key == "core.fsmonitor":
        return None if value.strip().lower() in FALSE | {"true", "yes", "on", "1"} else (
            f"`core.fsmonitor={value}` runs a program on every git command.")
    safe = SAFE_PROGRAM.get(key)
    if safe is None:
        for pattern, programs in PATTERN_KEYS:
            if pattern.match(key):
                safe = programs
                break
    if safe is not None and _unsafe(value, safe):
        return f"`{key}={value}` makes git run another program behind a git command."
    return None


def hidden_env(env: dict[str, str]) -> str | None:
    for name, safe in HIDDEN_ENV.items():
        if name in env and _unsafe(env[name], safe):
            return f"`{name}={env[name]}` makes git run another program."
    if "GIT_CONFIG_PARAMETERS" in env:
        return "`GIT_CONFIG_PARAMETERS` passes git settings that cannot be checked here."
    for key, value in _env_configs(env):
        reason = _config_hidden(key, value, False)
        if reason:
            return reason
    return None


def hidden_git(sub: str, args: list[str], configs: list[str], config_env: list[str]) -> str | None:
    for conf in configs:
        key, eq, value = conf.partition("=")
        reason = _config_hidden(key, value if eq else "true", False)
        if reason:
            return reason
    for spec in config_env:  # --config-env=key=ENVVAR: the value is not visible
        key = spec.partition("=")[0].lower()
        if _config_hidden(key, "?unknown;", False) or _config_bypass(key, "false", False):
            return f"`--config-env` sets `{key}` from a variable that cannot be checked here."
    if sub == "config":
        return _git_config_write(args, _config_hidden)
    return None
