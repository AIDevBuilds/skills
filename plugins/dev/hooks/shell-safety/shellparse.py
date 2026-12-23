"""Split a shell command line into the simple commands it would run.

Self-contained on purpose: each hook folder carries its own copy, so a hook can be
copied out alone. Keep copies identical (a test compares them when there are two).

What it handles: `;`, `&&`, `||`, `|`, `&`, newlines and parentheses as separators;
redirections (`> file`, `2>&1`) dropped; `$(...)`, `<(...)` and backticks parsed as commands of
their own and kept as one word; heredoc bodies dropped, unless they feed a shell, then parsed;
shell keywords (`if`, `then`, `do`, `!`, `{` ...) taken off the front; the body of a `for` loop
read once per value; `VAR=value` words split off (kept as the command's environment by
`split_with_env`, which also carries `export VAR=value` and a bare `VAR=value` forward to later
commands); wrappers unwrapped (sudo, doas, env, command, builtin, exec, nohup, time, nice, timeout,
xargs, eval, and `bash|sh|zsh|dash|ksh -c '...'`); the commands in `find -exec`.
Words only known when the command runs are marked in the environment: a `read` variable and what
`xargs` passes are `{input}`, and what `find` passes to `sh -c` is `{}`.
What it does not: run anything, expand variables, or see inside scripts and aliases.
"""

from __future__ import annotations

import os
import re
import shlex

SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
SEP_CHARS = set(";&|()\n")
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_MAX_DEPTH = 6
_OPERATORS = SEP_CHARS | {"<", ">"}
_HIDE = {c: 0xE000 + c for c in range(128)}
_SHOW = {v: k for k, v in _HIDE.items()}
_KEYWORDS = {"if", "then", "elif", "else", "fi", "while", "until", "do", "done", "esac", "coproc", "!", "{", "}"}
_MAX_VALUES = 64
INPUT = "{input}"  # stands for a word that comes from the input
FOUND = "{}"  # stands for a file that find passes


class ParseError(ValueError):
    """The text could not be split (unbalanced quotes and the like)."""


def _first_word(line: str) -> str:
    try:
        words = shlex.split(line, comments=True)
    except ValueError:
        words = line.split()
    words = [w for w in words if not _ASSIGN.match(w)]
    while words and words[0] in _KEYWORDS:
        words = words[1:]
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
        before = re.split(r"[;&|(]", line[:line.index("<<")])[-1]
        if _first_word(line) in SHELLS or _first_word(before) in SHELLS:
            scripts.append("\n".join(body))
    return "\n".join(kept), scripts


def _closing(text: str, i: int) -> int:
    """Index of the `)` that closes a `$(` whose contents start at `i`, or -1."""
    depth = 1
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "'":
            i = text.find("'", i + 1)
            if i < 0:
                return -1
        elif c == '"':
            i = _end_of_quote(text, i)
        elif c in "()":
            depth += 1 if c == "(" else -1
            if depth == 0:
                return i
        i += 1
    return -1


def _end_of_quote(text: str, i: int) -> int:
    """Index of the `"` that closes the one at `i`, or the end of the text."""
    i += 1
    while i < len(text) and text[i] != '"':
        if text[i] == "\\":
            i += 1
        elif text.startswith("$(", i):
            end = _closing(text, i + 2)
            i = end if end >= 0 else i + 1
        i += 1
    return i


def _prepare(text: str) -> tuple[str, list[str]]:
    """The text ready for shlex, and the commands inside `$(...)`, `<(...)` and backticks.

    shlex drops quoting and knows no substitutions, so `\\(`, `\\;`, `'('` and a whole `$(...)`
    become private characters here, and `_SHOW` turns them back once the text is split."""
    out: list[str] = []
    inner: list[str] = []
    quoted = False  # inside "..."
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\":
            plain = not quoted and text[i + 1:i + 2] in _OPERATORS and i + 1 < len(text)
            out.append(text[i + 1].translate(_HIDE) if plain else text[i:i + 2])
            i += 2
            continue
        if text.startswith("$(", i) or (not quoted and text[i:i + 2] in ("<(", ">(")):
            end = _closing(text, i + 2)
            if end >= 0:
                inner.append(text[i + 2:end])
                out.append(text[i:end + 1].translate(_HIDE))
                i = end + 1
                continue
        if c == "`":
            end = i + 1
            while end < len(text) and text[end] != "`":
                end += 2 if text[end] == "\\" else 1
            if end < len(text):
                inner.append(text[i + 1:end].replace("\\`", "`"))
                out.append(text[i:end + 1].translate(_HIDE))
                i = end + 1
                continue
        if c == '"':
            end = -1 if quoted else _end_of_quote(text, i)
            body = text[i + 1:end] if end >= 0 else ""
            if body and end < len(text) and set(body) <= _OPERATORS:
                out.append(body.translate(_HIDE))
                i = end + 1
                continue
            quoted = not quoted
        elif c == "'" and not quoted:
            end = text.find("'", i + 1)
            if end < 0:
                out.append(text[i:])
                break
            body = text[i + 1:end]
            out.append(body.translate(_HIDE) if body and set(body) <= _OPERATORS else text[i:end + 1])
            i = end + 1
            continue
        elif c == "#" and not quoted and (i == 0 or text[i - 1] in " \t\r" or text[i - 1] in _OPERATORS):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        out.append(c)
        i += 1
    return "".join(out), inner


def _tokens(text: str) -> list[str]:
    lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = ""  # _prepare has dropped the comments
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
    "xargs": {"-I", "-i", "-n", "-P", "-L", "-l", "-d", "-E", "-e", "-s", "-a", "-J", "-R", "-S", "--max-args",
              "--max-procs", "--delimiter", "--arg-file", "--replace", "--max-lines"},
    "command": set(), "builtin": set(), "exec": {"-a"}, "nohup": set(), "time": {"-f", "-o"},
}


def _assign(env: dict[str, str], word: str) -> None:
    key, _, value = word.partition("=")
    env[key] = value


def exec_commands(words: list[str]) -> list[list[str]]:
    """The commands that find's -exec, -execdir, -ok and -okdir run."""
    out, i = [], 0
    while i < len(words):
        i += 1
        if words[i - 1] in {"-exec", "-execdir", "-ok", "-okdir"}:
            start = i
            while i < len(words) and words[i] != ";" and not (words[i] == "+" and words[i - 1] == FOUND):
                i += 1
            out.append(words[start:i])
    return out


def unwrapped(words: list[str]) -> list[list[str]]:
    """The simple commands behind one argv: wrappers and `sh -c` taken off."""
    return [argv for _env, argv in _unwrap(words, 0, {"@": FOUND})]


def _unwrap(words: list[str], depth: int, env: dict[str, str]) -> list[tuple[dict[str, str], list[str]]]:
    """Peel wrappers off one simple command. May return several (bash -c 'a; b')."""
    env = dict(env)
    while words:
        while words and (words[0] in _KEYWORDS or words[0] == "function"):
            words = words[2 if words[0] == "function" else 1:]
        while words and _ASSIGN.match(words[0]):
            _assign(env, words[0])
            words = words[1:]
        if not words:
            return []
        name = os.path.basename(words[0])
        if name in _WRAP_ARGS:
            takes_arg = _WRAP_ARGS[name]
            i = 1
            placeholder = ""
            while i < len(words) and words[i].startswith("-"):
                flag = words[i]
                if name == "env" and flag in {"-S", "--split-string"} and i + 1 < len(words):
                    return split_with_env(words[i + 1], depth + 1, env)
                if name == "xargs" and flag[:2] in {"-I", "-J", "-i"}:
                    placeholder = flag[2:] or (words[i + 1] if flag != "-i" and i + 1 < len(words) else "{}")
                i += 2 if flag in takes_arg and flag != "-i" else 1
            if name == "timeout" and i < len(words):
                i += 1  # the duration
            if name == "env":
                while i < len(words) and _ASSIGN.match(words[i]):
                    _assign(env, words[i])
                    i += 1
            words = words[i:]
            if name == "xargs":
                env["@"] = INPUT
                if placeholder:
                    words = [w.replace(placeholder, INPUT) for w in words]
            continue
        if name == "find":
            return [(env, words)] + [c for cmd in exec_commands(words)
                                     for c in _unwrap(cmd, depth + 1, {**env, "@": FOUND})]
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
    text, inner = _prepare(text)
    for script in inner:
        result.extend(split_with_env(script, depth + 1, env))
    segments = [[w.translate(_SHOW) for w in seg] for seg in _segments(_tokens(text))]
    _run(segments, depth, env, _MAX_VALUES, result)
    return result


def _loop_end(segments: list[list[str]], i: int) -> int:
    """Index of the segment with the `done` that closes the loop starting at `i`."""
    depth = 0
    for j in range(i, len(segments)):
        for w in segments[j]:
            if w in {"for", "select", "while", "until"}:
                depth += 1
            elif w == "done":
                depth -= 1
                if depth == 0:
                    return j
            if w not in _KEYWORDS:
                break
    return len(segments)


def _run(segments: list[list[str]], depth: int, env: dict[str, str], limit: int, result: list) -> None:
    """Add the commands of the segments to `result`, carrying variables forward in `env`."""
    i = 0
    while i < len(segments):
        seg = segments[i]
        words = seg
        while words and words[0] in _KEYWORDS:
            words = words[1:]
        i += 1
        if words[:1] in (["for"], ["select"]) and len(words) > 1:
            end = _loop_end(segments, i - 1)
            values = (words[3:] if words[2:3] == ["in"] else [env.get("@", "$@")]) or [""]
            if len(values) > limit:
                values = values[:limit] + ["$(more values)"]
            for value in values:
                env[words[1]] = value
                _run(segments[i:end], depth, env, max(1, limit // len(values)), result)
            i = max(i, end)
            continue
        found = _unwrap(seg, depth, env)
        if not found and words and all(_ASSIGN.match(w) for w in words):
            for w in words:  # `OUT=dist; rm -rf "$OUT"`: a shell variable for later commands
                _assign(env, w)
        result.extend(found)
        for _cmd_env, argv in found:
            if argv and argv[0] in {"export", "declare", "typeset", "local", "readonly"}:
                for w in argv[1:]:
                    if _ASSIGN.match(w):
                        _assign(env, w)
            elif argv and argv[0] == "read":
                env.update({w: INPUT for w in argv[1:] if re.fullmatch(r"[A-Za-z_]\w*", w)})


def split_commands(text: str, depth: int = 0) -> list[list[str]]:
    """Every simple command in `text`, wrappers removed, as argv lists."""
    return [argv for _env, argv in split_with_env(text, depth)]
