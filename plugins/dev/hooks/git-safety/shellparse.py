"""Split a shell command line into the simple commands it would run.

Self-contained on purpose: each hook folder carries its own copy, so a hook can be
copied out alone. Keep copies identical (a test compares them when there are two).

What it handles: `;`, `&&`, `||`, `|`, `&`, newlines and parentheses as separators;
redirections (`> file`, `2>&1`) dropped; `$(...)` and backticks parsed as commands of
their own; heredoc bodies dropped, unless they feed a shell, then parsed; leading
`VAR=value` words split off (kept as the command's environment by `split_with_env`, which also
carries `export VAR=value` and a bare `VAR=value` forward to later commands); wrappers unwrapped (sudo, doas, env, command, builtin, exec,
nohup, time, nice, timeout, xargs, eval, and `bash|sh|zsh|dash|ksh -c '...'`).
What it does not: run anything, expand variables, or see inside scripts and aliases.
"""

from __future__ import annotations

import os
import re
import shlex

SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
SEP_CHARS = set(";&|()\n")
_SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_MAX_DEPTH = 6
_OPERATORS = SEP_CHARS | {"<", ">"}
_HIDE = {ord(c): 0xE000 + ord(c) for c in _OPERATORS}
_SHOW = {v: k for k, v in _HIDE.items()}


class ParseError(ValueError):
    """The text could not be split (unbalanced quotes and the like)."""


def _first_word(line: str) -> str:
    try:
        words = shlex.split(line, comments=True)
    except ValueError:
        words = line.split()
    words = [w for w in words if not _ASSIGN.match(w)]
    while words and os.path.basename(words[0]) in {"sudo", "doas", "env", "command", "exec", "nohup"}:
        words = [w for w in words[1:] if not w.startswith("-") and not _ASSIGN.match(w)]
    return os.path.basename(words[0]) if words else ""


def _strip_heredocs(text: str) -> tuple[str, list[str]]:
    """Remove heredoc bodies. Bodies fed to a shell come back as extra scripts."""
    lines = text.split("\n")
    kept: list[str] = []
    scripts: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        match = _HEREDOC.search(line.replace("<<<", "   "))
        if not match:
            continue
        delim = match.group(2)
        body: list[str] = []
        while i < len(lines) and lines[i].strip() != delim:
            body.append(lines[i])
            i += 1
        i += 1  # the closing delimiter
        if _first_word(line) in SHELLS:
            scripts.append("\n".join(body))
    return "\n".join(kept), scripts


def _hide_literal_operators(text: str) -> str:
    """`\\(`, `\\;` and `'('` are plain words, not shell operators, but shlex drops the quoting.
    They become private characters here, and `_SHOW` turns them back once the text is split."""
    out: list[str] = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\":
            out.append(text[i + 1].translate(_HIDE) if text[i + 1:i + 2] in _OPERATORS else text[i:i + 2])
            i += 2
        elif c in "'\"":
            end = i + 1
            while end < len(text) and text[end] != c:
                end += 2 if c == '"' and text[end] == "\\" else 1
            body = text[i + 1:end]
            out.append(body.translate(_HIDE) if body and end < len(text) and set(body) <= _OPERATORS
                       else text[i:end + 1])
            i = end + 1
        elif c == "#" and (i == 0 or text[i - 1] in " \t\r" or text[i - 1] in _OPERATORS):
            end = text.find("\n", i)
            end = len(text) if end < 0 else end
            out.append(text[i:end])
            i = end
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _tokens(text: str) -> list[str]:
    lex = shlex.shlex(_hide_literal_operators(text), posix=True, punctuation_chars=";&|()<>\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = "#"
    try:
        return list(lex)
    except ValueError as exc:
        raise ParseError(str(exc)) from exc


def _segments(tokens: list[str]) -> list[list[str]]:
    out: list[list[str]] = []
    cur: list[str] = []
    skip_next = False
    for tok in tokens:
        if skip_next:
            skip_next = False
            continue
        if tok and set(tok) <= (SEP_CHARS | {"<", ">"}):
            if "<" in tok or ">" in tok:
                if cur and cur[-1].isdigit():
                    cur.pop()  # the fd number in 2>file
                skip_next = True  # the redirect target
                continue
            if cur:
                out.append(cur)
            cur = []
            continue
        cur.append(tok)
    if cur:
        out.append(cur)
    return out


_WRAP_ARGS = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U", "-T"},
    "doas": {"-u", "-C"},
    "env": {"-u", "-C", "--unset", "--chdir"},
    "nice": {"-n", "--adjustment"},
    "timeout": {"-s", "-k", "--signal", "--kill-after"},
    "xargs": {"-I", "-i", "-n", "-P", "-L", "-l", "-d", "-E", "-e", "-s", "-a", "--max-args",
              "--max-procs", "--delimiter", "--arg-file", "--replace", "--max-lines"},
    "command": set(), "builtin": set(), "exec": {"-a"}, "nohup": set(), "time": {"-f", "-o"},
}


def _assign(env: dict[str, str], word: str) -> None:
    key, _, value = word.partition("=")
    env[key] = value


def _unwrap(words: list[str], depth: int, env: dict[str, str]) -> list[tuple[dict[str, str], list[str]]]:
    """Peel wrappers off one simple command. May return several (bash -c 'a; b')."""
    env = dict(env)
    while words:
        while words and _ASSIGN.match(words[0]):
            _assign(env, words[0])
            words = words[1:]
        if not words:
            return []
        name = os.path.basename(words[0])
        if name in _WRAP_ARGS:
            takes_arg = _WRAP_ARGS[name]
            i = 1
            while i < len(words) and words[i].startswith("-"):
                flag = words[i]
                if name == "env" and flag in {"-S", "--split-string"} and i + 1 < len(words):
                    return split_with_env(words[i + 1], depth + 1, env)
                i += 2 if flag in takes_arg else 1
            if name == "timeout" and i < len(words):
                i += 1  # the duration
            if name == "env":
                while i < len(words) and _ASSIGN.match(words[i]):
                    _assign(env, words[i])
                    i += 1
            words = words[i:]
            continue
        if name == "eval":
            return split_with_env(" ".join(words[1:]), depth + 1, env)
        if name in SHELLS:
            for i, w in enumerate(words[1:], start=1):
                if w.startswith("-") and not w.startswith("--") and "c" in w[1:]:
                    if i + 1 < len(words):
                        return split_with_env(words[i + 1], depth + 1, env)
                    return []
            return [(env, words)]
        return [(env, words)]
    return []


def split_with_env(text: str, depth: int = 0,
                   env: dict[str, str] | None = None) -> list[tuple[dict[str, str], list[str]]]:
    """Every simple command in `text` as (environment, argv): the `VAR=value` words in front of
    it, from `env VAR=value`, from an outer command (`X=1 bash -c '...'`) and from an earlier
    `VAR=value` or `export VAR=value` in the same text."""
    if depth > _MAX_DEPTH or not text.strip():
        return []
    env = dict(env or {})
    text = text.replace("\\\n", " ")
    text, scripts = _strip_heredocs(text)
    result: list[tuple[dict[str, str], list[str]]] = []
    for script in scripts:
        result.extend(split_with_env(script, depth + 1, env))
    for match in _SUBST.finditer(text):
        result.extend(split_with_env(match.group(1) or match.group(2) or "", depth + 1, env))
    for seg in _segments(_tokens(text)):
        seg = [w.translate(_SHOW) for w in seg]
        found = _unwrap(seg, depth, env)
        if not found and seg and all(_ASSIGN.match(w) for w in seg):
            for w in seg:  # `OUT=dist; rm -rf "$OUT"`: a shell variable for later commands
                _assign(env, w)
        result.extend(found)
        for cmd_env, argv in found:
            if argv and argv[0] in {"export", "declare", "typeset"}:
                for w in argv[1:]:
                    if _ASSIGN.match(w):
                        _assign(env, w)
    return result


def split_commands(text: str, depth: int = 0) -> list[list[str]]:
    """Every simple command in `text`, wrappers removed, as argv lists."""
    return [argv for _env, argv in split_with_env(text, depth)]
