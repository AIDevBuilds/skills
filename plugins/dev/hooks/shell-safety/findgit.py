"""Would this `find` delete something in the repository's .git folder?

The conditions are worked out on a few names every .git folder has. A condition that needs the
real file (its age, size, owner) counts as "maybe", and "maybe" is treated as yes.
"""

from __future__ import annotations

import fnmatch
import os
import re

from shellparse import unwrapped

RM = {"rm", "unlink", "shred"}
EXEC = {"-exec", "-execdir", "-ok", "-okdir"}
ONE_ARG = re.compile(r"-(i?name|i?path|i?wholename|i?lname|i?regex|x?type|size|[amcB](time|min)|newer\w*|a?newer|user|group|perm|"
                     r"maxdepth|mindepth|samefile|links|inum|fstype|regextype|printf|fprint0?|fls|used|uid|gid|flags|context)$")
# (path below .git, type, empty). The empty folders matter: without refs/ git no longer sees a repository.
SAMPLES = [("", "d", False), ("HEAD", "f", False), ("config", "f", False), ("index", "f", False), ("refs", "d", False),
           ("refs/tags", "d", True), ("refs/heads/main", "f", False), ("logs/HEAD", "f", False), ("hooks/pre-commit", "f", False),
           ("objects/4b/825dc642cb6eb9a060e54bf8d69288fbee4904", "f", False),
           ("objects/pack/pack-4b825dc642cb6eb9a060e54bf8d69288fbee4904.pack", "f", False)]


def removals(cmd: list[str]) -> list[list[str]]:
    """The deleting commands that an -exec runs, also through `sh -c`."""
    return [argv for argv in unwrapped(cmd) if argv and os.path.basename(argv[0]) in RM]


def _not(v):
    return None if v is None else not v


class _Find:
    """One walk of the expression for one path. Values: True, False, None (maybe)."""

    def __init__(self, words: list[str], path: str, kind: str, empty: bool, depth: int):
        self.w, self.i = words, 0
        self.path, self.kind, self.empty, self.depth = path, kind, empty, depth
        self.deleted, self.pruned = False, False

    def peek(self) -> str:
        return self.w[self.i] if self.i < len(self.w) else ""

    def either(self, live):
        value = self.both(live)
        while self.peek() in ("-o", "-or", ","):
            comma = self.peek() == ","
            self.i += 1
            right = self.both(live if comma else live and value is not True)
            value = right if comma else True if value is True or right is True else None if None in (value, right) else False
        return value

    def both(self, live):
        value = True
        while self.peek() and self.peek() not in ("-o", "-or", ",", ")", "\\)"):
            if self.peek() in ("-a", "-and"):
                self.i += 1
                continue
            right = self.one(live and value is not False)
            value = False if False in (value, right) else None if None in (value, right) else True
        return value

    def one(self, live):
        word = self.peek()
        self.i += 1
        if word in ("!", "-not", "\\!"):
            return _not(self.one(live))
        if word in ("(", "\\("):
            value = self.either(live)
            self.i += 1
            return value
        if word in EXEC:
            start = self.i
            while self.peek() and self.peek() not in (";", "\\;") and not (self.peek() == "+" and self.w[self.i - 1] == "{}"):
                self.i += 1
            cmd = self.w[start:self.i]
            self.i += 1
            for argv in removals(cmd) if live else []:
                whole = any(re.match(r"-[a-zA-Z]*[rR]", c) or c == "--recursive" for c in argv[1:])
                self.deleted |= self.kind == "f" or whole
            return None
        if word == "-delete":
            if live:
                self.deleted |= self.kind == "f" or self.empty
            return True
        if word == "-prune":
            self.pruned |= bool(live)
            return True
        arg = ""
        if ONE_ARG.match(word):
            arg = self.peek()
            self.i += 1
        elif word == "-fprintf":
            self.i += 2
        name = os.path.basename(self.path)
        if word in ("-name", "-iname", "-path", "-wholename", "-ipath", "-iwholename"):
            text = name if word.endswith("name") and "whole" not in word else self.path
            if word.startswith("-i"):
                text, arg = text.lower(), arg.lower()
            return fnmatch.fnmatchcase(text, arg.replace("[^", "[!"))
        if word in ("-regex", "-iregex"):
            try:
                return bool(re.fullmatch(re.sub(r"\\([(){}|])", r"\1", arg), self.path, re.I if word == "-iregex" else 0))
            except re.error:
                return None
        if word in ("-type", "-xtype"):
            return self.kind in arg.split(",")
        if word == "-empty":
            return self.empty
        if word in ("-false",):
            return False
        if word == "-maxdepth":
            return True if not arg.isdigit() else self.depth <= int(arg)
        if word == "-mindepth":
            return True if not arg.isdigit() else self.depth >= int(arg)
        if word in ("-print", "-print0", "-ls", "-true", "-depth", "-d", "-xdev", "-mount", "-follow", "-regextype", "-printf", "-daystart",
                    "-noleaf", "-nowarn", "-warn", "-fprint", "-fprint0", "-fls", "-fprintf"):
            return True
        return None


def reaches_git(args: list[str], start: str, git_dir: str) -> bool:
    """`args` are find's arguments, `git_dir` is .git as seen from the start folder."""
    first = next((i for i, a in enumerate(args) if a.startswith("-") and a not in ("-H", "-L", "-P", "-E", "-X", "-x", "-s") or a in ("(", "!", "\\(", "\\!")), len(args))
    words = args[first:]
    # The depth limits hold for the whole search, wherever they stand.
    limits, rest, i = [], [], 0
    while i < len(words):
        if words[i] in ("-maxdepth", "-mindepth") and i + 1 < len(words):
            limits += words[i:i + 2]
            i += 2
        else:
            rest.append(words[i])
            i += 1
    late = "-delete" in words or "-depth" in words  # contents first, so -prune comes too late
    top = start.rstrip("/") + "/" + git_dir
    base = git_dir.count("/") + 1
    cut = False
    for below, kind, empty in SAMPLES:
        path = f"{top}/{below}" if below else top
        depth = base + (below.count("/") + 1 if below else 0)
        if cut and below:
            continue
        if _Find(limits, path, kind, empty, depth).both(True) is False:
            continue
        f = _Find(rest, path, kind, empty, depth)
        f.either(True)
        if f.deleted:
            return True
        if not below and f.pruned and not late:
            cut = True
    return False
