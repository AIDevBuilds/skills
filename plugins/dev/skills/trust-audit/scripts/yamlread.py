"""Reads the part of YAML that lockfiles and GitHub workflows use. Standard library only.

parse(text) gives dicts, lists and Text (a str that knows its line number). Every scalar stays text:
no true/false, no numbers. Handled: nested maps and lists, quotes, comments, `|` and `>` blocks,
flow lists and maps on one or more lines, `&anchor` and `*alias` for whole values. Anything else
raises Unreadable, so a caller never mistakes a file it could not read for a clean one.
"""
from __future__ import annotations

import re


class Unreadable(ValueError):
    pass


class Text(str):
    line = 0

    def __new__(cls, value: str, line: int = 0):
        t = super().__new__(cls, value)
        t.line = line
        return t


KEY = re.compile(r"""((?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#"'\[\]{},&*!|>%@`-][^#]*?|-[^\s#][^#]*?|[^\s"'\[\]{},][^:#]*?))\s*:(?=\s|$)""")
BLOCK = re.compile(r"[|>][+-]?\d?[+-]?$")


def _strip_comment(s: str) -> str:
    quote = ""
    for i, c in enumerate(s):
        if quote:
            if c == quote and not (quote == '"' and s[i - 1] == "\\"):
                quote = ""
        elif c in "\"'" and (i == 0 or s[i - 1] in " [{,:"):
            quote = c
        elif c == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
    return s.rstrip()


def _unquote(s: str, line: int) -> Text:
    s = s.strip()
    if len(s) > 1 and s[0] == s[-1] == '"':
        s = re.sub(r'\\(.)', lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), s[1:-1])
    elif len(s) > 1 and s[0] == s[-1] == "'":
        s = s[1:-1].replace("''", "'")
    return Text(s, line)


class _Reader:
    def __init__(self, text: str):
        self.raw = text.replace("\r\n", "\n").split("\n")
        self.i = 0
        self.anchors: dict = {}

    def peek(self):
        """(indent, content) of the next line with content, or None."""
        while self.i < len(self.raw):
            line = self.raw[self.i]
            s = _strip_comment(line)
            if s.strip() and s.strip() != "---":
                if "\t" in line[:len(line) - len(line.lstrip())]:
                    raise Unreadable(f"line {self.i + 1}: tab in the indentation")
                return len(s) - len(s.lstrip(" ")), s.strip()
            self.i += 1
        return None

    def node(self, indent: int):
        got = self.peek()
        if got is None or got[0] < indent:
            return Text("", self.i)
        at, s = got
        if s == "-" or s.startswith("- "):
            return self.sequence(at)
        if KEY.match(s):
            return self.mapping(at)
        self.i += 1
        return self.value(s, at, self.i)

    def sequence(self, at: int) -> list:
        out = []
        while True:
            got = self.peek()
            if got is None or got[0] != at or not (got[1] == "-" or got[1].startswith("- ")):
                if got and got[0] > at:
                    raise Unreadable(f"line {self.i + 1}: unexpected indentation")
                return out
            rest = got[1][1:].lstrip()
            if not rest:
                self.i += 1
                out.append(self.node(at + 1))
                continue
            inner = at + (len(got[1]) - len(rest))
            if KEY.match(rest) or rest == "-" or rest.startswith("- "):
                # `- key: value`: read the rest of the line as the first line of a nested block
                self.raw[self.i] = " " * inner + self.raw[self.i][inner:]
                out.append(self.node(inner))
            else:
                self.i += 1
                out.append(self.value(rest, at, self.i))

    def mapping(self, at: int) -> dict:
        out: dict = {}
        while True:
            got = self.peek()
            if got is None or got[0] < at:
                return out
            m = KEY.match(got[1])
            if got[0] > at or not m:
                if got[0] == at and (got[1] == "-" or got[1].startswith("- ")):
                    return out
                raise Unreadable(f"line {self.i + 1}: cannot read `{got[1][:60]}`")
            self.i += 1
            line = self.i
            key, rest = _unquote(m[1], line), got[1][m.end():].strip()
            anchor = re.match(r"&(\S+)\s*", rest)
            if anchor:
                rest = rest[anchor.end():]
            if rest:
                value = self.value(rest, at, line)
            else:
                nxt = self.peek()
                same = nxt and nxt[0] == at and (nxt[1] == "-" or nxt[1].startswith("- "))
                value = self.sequence(at) if same else self.node(at + 1)
            if anchor:
                self.anchors[anchor[1]] = value
            if key == "<<" and isinstance(value, dict):
                out = {**value, **out}
            else:
                out[key] = value

    def value(self, s: str, at: int, line: int):
        if BLOCK.match(s):
            return self.block(at, s[0], line)
        if s[0] in "[{":
            while not self.closed(s):
                if self.i >= len(self.raw):
                    raise Unreadable(f"line {line}: a bracket is not closed")
                s += " " + _strip_comment(self.raw[self.i]).strip()
                self.i += 1
            value, end = self.flow(s, 0, line)
            if s[end:].strip():
                raise Unreadable(f"line {line}: text after a closing bracket")
            return value
        if s[0] == "*":
            if s[1:] not in self.anchors:
                raise Unreadable(f"line {line}: unknown alias {s}")
            return self.anchors[s[1:]]
        if s[0] == "!":
            raise Unreadable(f"line {line}: tags such as {s.split()[0]} are not read")
        # a plain or quoted scalar may go on over deeper lines
        while self.i < len(self.raw):
            nxt = self.raw[self.i]
            open_quote = s[0] in "\"'" and not (len(s) > 1 and s[-1] == s[0])
            if not open_quote and (not nxt.strip() or len(nxt) - len(nxt.lstrip()) <= at or s[0] in "\"'"):
                break
            if not open_quote and re.search(r":(?:\s|$)", _strip_comment(nxt)):
                raise Unreadable(f"line {self.i + 1}: unexpected indentation")
            s += " " + (nxt.strip() if open_quote else _strip_comment(nxt).strip())
            self.i += 1
        return _unquote(s, line)

    def block(self, at: int, style: str, line: int) -> Text:
        lines, depth = [], None
        while self.i < len(self.raw):
            raw = self.raw[self.i]
            n = len(raw) - len(raw.lstrip(" "))
            if raw.strip():
                if n <= at:
                    break
                depth = n if depth is None else depth
            lines.append(raw[depth or 0:])
            self.i += 1
        return Text(("\n" if style == "|" else " ").join(lines).rstrip(), line + 1)

    @staticmethod
    def closed(s: str) -> bool:
        depth, quote = 0, ""
        for c in s:
            if quote:
                quote = "" if c == quote else quote
            elif c in "\"'":
                quote = c
            elif c in "[{":
                depth += 1
            elif c in "]}":
                depth -= 1
        return depth == 0

    def flow(self, s: str, i: int, line: int):
        """The value that starts at s[i], and the index after it."""
        def skip(j):
            while j < len(s) and s[j] == " ":
                j += 1
            return j
        i = skip(i)
        if s[i] in "[{":
            close = "]" if s[i] == "[" else "}"
            out: list | dict = [] if close == "]" else {}
            i = skip(i + 1)
            while s[i] != close:
                item, i = self.flow(s, i, line)
                i = skip(i)
                if isinstance(out, dict):
                    value = Text("", line)
                    if s[i] == ":":
                        value, i = self.flow(s, i + 1, line)
                        i = skip(i)
                    out[item] = value
                else:
                    out.append(item)
                if s[i] == ",":
                    i = skip(i + 1)
                elif s[i] != close:
                    raise Unreadable(f"line {line}: cannot read a bracket list")
            return out, i + 1
        if s[i] in "\"'":
            end = i + 1
            while s[end] != s[i] or (s[i] == '"' and s[end - 1] == "\\"):
                end += 1
            return _unquote(s[i:end + 1], line), end + 1
        end = i
        while end < len(s) and s[end] not in ",]}" and not (s[end] == ":" and s[end + 1:end + 2] in ("", " ")):
            end += 1
        return Text(s[i:end].strip(), line), end


def parse(text: str):
    r = _Reader(text)
    try:
        if r.peek() is None:
            return {}
        out = r.node(0)
        left = r.peek()
    except (IndexError, RecursionError) as exc:
        raise Unreadable(f"line {r.i + 1}: {type(exc).__name__}") from exc
    if left:
        raise Unreadable(f"line {r.i + 1}: cannot read `{left[1][:60]}`")
    return out
