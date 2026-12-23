#!/usr/bin/env python3
"""Lists the comments a change brought in, and proves afterwards that only comments were edited.

  prune_comments.py list [--base REF]        comments on lines this branch or working tree adds, and older ones
                                             beside changed code; prints a snapshot id
  prune_comments.py list <file or folder>... every comment in these files
  prune_comments.py check <id>               code the same as in the snapshot? tool comments all there? 0 yes, 1 no

A comment marked TOOL is read by a program (a linter, a compiler, a licence scan): `check` fails when
one is gone or changed. Copies are kept in the system temp folder. Nothing in the repository is written.
Standard library only.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import time
import tokenize
from pathlib import Path

# name: (line comment marks, block pairs, string quotes)
C = (("//",), (("/*", "*/"),), "\"'")
FAMILY = {
    "js": (("//",), (("/*", "*/"),), "\"'`"), "c": C, "go": (("//",), (("/*", "*/"),), "\"'`"), "rust": (("//",), (("/*", "*/"),), '"'),
    "php": (("//", "#"), (("/*", "*/"),), "\"'"), "css": ((), (("/*", "*/"),), "\"'"), "scss": C,
    "hash": (("#",), (), "\"'"), "ruby": (("#",), (("\n=begin", "\n=end"),), "\"'"), "yaml": (("#",), (), "\"'"),
    "sql": (("--",), (("/*", "*/"),), "\"'"), "html": ((), (("<!--", "-->"),), ""), "lua": (("--",), (("--[[", "]]"),), "\"'"),
    "python": (("#",), (), ""),
}
EXT = {
    **dict.fromkeys("js jsx mjs cjs ts tsx mts cts".split(), "js"),
    **dict.fromkeys("c h cc cpp hpp cs java kt kts swift scala dart m groovy gradle proto".split(), "c"),
    "go": "go", "rs": "rust", "php": "php", "css": "css", **dict.fromkeys(("scss", "less"), "scss"),
    **dict.fromkeys("sh bash zsh toml tf r pl ex exs conf ini".split(), "hash"), "rb": "ruby", **dict.fromkeys(("yml", "yaml"), "yaml"),
    "sql": "sql", **dict.fromkeys(("html", "xml", "svg"), "html"), "lua": "lua", **dict.fromkeys(("py", "pyi"), "python"),
}
NAMES = {"Dockerfile": "hash", "Makefile": "hash", "Gemfile": "ruby", "Rakefile": "ruby"}
SKIP = re.compile(r"(^|/)(node_modules|vendor|dist|build|\.venv|third_party)/|\.min\.|\.(lock|snap)$|(^|/)(package-lock|pnpm-lock)")

TOOL = re.compile(
    r"eslint|@ts-|tslint:|prettier-ignore|biome-ignore|oxlint|istanbul ignore|[cv]8 ignore|webpack\w+:|@vite-ignore|[#@]__\w+__|sourceMappingURL"
    r"|^/// ?<|@jsx|@flow|@(jest|vitest)-environment|\bnoqa\b|type:\s*ignore|\bpylint:|\bmypy:|\bruff:|\bpyright:|\bfmt:|\bisort:|\byapf:"
    r"|pragma|\bnosec\b|\bnolint|^//go:|^//\s*\+build|^//export |^//line |^//\s*(Unordered output|Output):|lint:ignore|\bNOLINT|clang-format"
    r"|clang-tidy|shellcheck |rubocop:|frozen_string_literal|coding[:=]\s*[-\w]+|^#!|@formatter:|CHECKSTYLE|NOSONAR|noinspection|swiftlint:"
    r"|ktlint|phpcs:|@phpstan|@psalm|hadolint|^#\s*syntax=|yaml-language-server|SPDX-|copyright|licen[sc]e|@preserve|^/\*!|do not edit"
    r"|@generated|gitleaks:|nosemgrep|c?spell[: -]|markdownlint|renovate:|zizmor:|^//\s*SAFETY:|^# %%|^#\s*-\*-|\bvim?:|\bregion\b", re.I)


def die(msg: str):
    print(f"prune-comments: {msg}", file=sys.stderr)
    raise SystemExit(2)


def git(root, *a: str, ok: bool = False) -> str:
    p = subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, errors="replace")
    if p.returncode and not ok:
        die(p.stderr.strip() or f"git {a[0]} failed")
    return p.stdout


def kind_of(path: str, text: str = "") -> str | None:
    name = Path(path).name
    if SKIP.search(path):
        return None
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in EXT:
        return EXT[ext]
    if name in NAMES or name.startswith("Dockerfile"):
        return NAMES.get(name, "hash")
    first = text[:80].split("\n")[0]
    if not ext and first.startswith("#!"):
        return "python" if "python" in first else "js" if "node" in first else "ruby" if "ruby" in first else "hash"
    return None


# ---- reading a file into code, strings and comments -------------------------------------------------

def split(text: str, kind: str, jsx: bool = False) -> list:
    """[(what, text, first line)] with what in code, str, com."""
    line_marks, blocks, quotes = FAMILY[kind]
    out, i, n, start = [], 0, len(text), 0
    stack: list = []  # open ${ of template literals: the brace depth in each

    def push(what: str, a: int, b: int):
        if b > a:
            out.append((what, text[a:b], text.count("\n", 0, a) + 1))

    def template(j: int) -> int:
        """From inside a template literal to its end, or to the ${ that opens code."""
        while j < n:
            if text[j] == "\\":
                j += 2
                continue
            if text[j] == "`":
                return j + 1
            if kind == "js" and text.startswith("${", j):
                stack.append(0)
                return j + 2
            j += 1
        return n

    while i < n:
        ch = text[i]
        block = next((b for b in blocks if text.startswith(b[0], i)), None)
        if kind == "ruby" and i == 0 and text.startswith("=begin"):
            block = ("=begin", "\n=end")
        if block:
            end = text.find(block[1], i + len(block[0]))
            end = n if end < 0 else end + len(block[1])
            if kind == "rust":  # they nest
                depth, j = 1, i + 2
                while j < n and depth:
                    depth += text.startswith("/*", j) - text.startswith("*/", j)
                    j += 2 if text[j:j + 2] in ("/*", "*/") else 1
                end = j
            a, b = i, end
            if jsx:  # {/* ... */} between tags is one comment
                left = text[:i].rstrip()
                right = re.match(r"\s*\}", text[end:])
                before = left[:-1].rstrip()
                if left.endswith("{") and right and before[-1:] in (">", "}") and not before.endswith("=>"):
                    a, b = len(left) - 1, end + right.end()
            push("code", start, a)
            push("com", a + (block[0][0] == "\n"), b)
            i = start = b
            continue
        mark = next((m for m in line_marks if text.startswith(m, i)), None)
        if mark == "#" and kind in ("hash", "yaml", "ruby") and i and not text[i - 1].isspace() and text[i - 1] not in ";(":
            mark = None  # $#, ${x#y}, a#b
        if mark == "//" and i and text[i - 1] == ":" and kind in ("js", "scss"):
            mark = None  # a web address in JSX text or in url(...)
        if mark:
            end = text.find("\n", i)
            end = n if end < 0 else end
            push("code", start, i); push("com", i, end)
            i = start = end
            continue
        if stack and ch in "{}":
            if ch == "}" and stack[-1] == 0:
                stack.pop()
                push("code", start, i)
                end = template(i + 1)
                push("str", i, end)
                i = start = end
                continue
            stack[-1] += 1 if ch == "{" else -1
        if ch in quotes and quotes:
            if ch == "`" and kind == "js":
                end = template(i + 1)
            elif ch == "`":
                end = text.find("`", i + 1) + 1 or n
            else:
                triple = text[i:i + 3] == ch * 3 and kind in ("c", "hash")
                end = i + (3 if triple else 1)
                while end < n:
                    if text[end] == "\\" and not (kind in ("hash", "ruby", "yaml", "sql") and ch == "'"):
                        end += 2
                        continue
                    if text.startswith(ch * 3 if triple else ch, end):
                        end += 3 if triple else 1
                        break
                    if text[end] == "\n" and not triple and kind not in ("hash", "ruby", "yaml", "sql", "php"):
                        break  # an apostrophe in JSX text, or a lifetime: not a string
                    end += 1
                end = min(end, n)
                if ch == "'" and kind in ("hash", "yaml") and re.search(r"\w$", text[start:i]) and "\n" in text[i:end]:
                    i += 1
                    continue  # don't, in plain text
            push("code", start, i); push("str", i, end)
            i = start = end
            continue
        if ch == "/" and kind == "js":
            before = text[start:i].rstrip() or next((t for w, t, _ in reversed(out) if w != "com" and t.strip()), "").rstrip()
            if not before or before[-1] in "(,=:[!&|?{};+-*%~^<>\n" or re.search(r"\b(return|typeof|case|in|of|yield|await|=>)$", before):
                m = re.match(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/\w*", text[i:])
                if m:
                    push("code", start, i); push("str", i, i + m.end())
                    i = start = i + m.end()
                    continue
        if kind == "hash":  # a here-document is text
            m = re.match(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n", text[i:])
            if m:
                end = re.compile(rf"^\s*{m[2]}\s*$", re.M).search(text, i + m.end())
                stop = end.end() if end else n
                push("code", start, i); push("str", i, stop)
                i = start = stop
                continue
        i += 1
    push("code", start, n)
    return out


def doc_ranges(text: str) -> list:
    """(first, last) lines of the docstrings of a Python file."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            d = node.body[0]
            if isinstance(d, ast.Expr) and isinstance(d.value, ast.Constant) and isinstance(d.value.value, str):
                out.append((d.lineno, d.end_lineno))
    return out


def comments(text: str, kind: str, path: str) -> list:
    """[{first, last, text, alone, sort}], with a run of whole-line comments as one."""
    lines = text.split("\n")
    raw = []
    if kind == "python":
        try:
            for t in tokenize.generate_tokens(io.StringIO(text).readline):
                if t.type == tokenize.COMMENT:
                    raw.append((t.start[0], t.end[0], t.string, not t.line[:t.start[1]].strip()))
        except (tokenize.TokenError, IndentationError, SyntaxError):
            return []
        raw += [(a, b, "\n".join(lines[a - 1:b]).strip(), True) for a, b in doc_ranges(text)]
        raw.sort()
    else:
        for what, t, n in split(text, kind, path.endswith(("jsx", "tsx"))):
            if what == "com":
                last = n + t.count("\n")
                raw.append((n, last, t, lines[n - 1].strip().startswith(t.split("\n")[0].strip())))
    out: list = []
    for first, last, t, alone in raw:
        block = t.startswith(("/*", "{", '"""', "'''", 'r"""', "<!--", "=begin"))
        sort = "TOOL" if is_tool(t, first, lines) else "doc" if re.match(r"/\*\*|///|//!|r?(\"\"\"|''')|=begin", t) else ""
        prev = out[-1] if out else None
        if prev and alone and prev["alone"] and not block and not prev["block"] and prev["last"] == first - 1 and prev["sort"] == sort != "TOOL" \
                and indent(lines[first - 1]) == indent(lines[prev["last"] - 1]):
            prev["last"], prev["text"] = last, prev["text"] + "\n" + t
            continue
        out.append({"first": first, "last": last, "text": t, "alone": alone, "sort": sort, "block": block})
    for c in out:
        if not c["sort"] and looks_like_code(c["text"]):
            c["sort"] = "code?"
    return out


def indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def is_tool(t: str, first: int, lines: list) -> bool:
    if TOOL.search(t):
        return True
    # A pinned action: "uses: x@<sha>  # v4" is read by update bots.
    return bool(re.search(r"\buses:\s*\S+@[0-9a-f]{40}", lines[first - 1]))


def looks_like_code(t: str) -> bool:
    body = [re.sub(r"^\s*(//+|#+|\*|/\*+|--|\{/\*|<!--)\s?|\s*(\*/\}?|-->)$", "", l).strip() for l in t.split("\n")]
    body = [l for l in body if l]
    code = [l for l in body if re.search(r"[;{}]$|^\w[\w.]*\(.*\)[;:]?$|^(const|let|var|return|import|from|def|if|for|while|func|fn|class)\b.*[(){}=:]"
                                         r"|^[\w.\[\]]+\s*[-+*/]?=\s*\S|^</?\w+.*>$|^@\w+(\(.*\))?$", l)]
    return bool(body) and len(code) * 2 > len(body)


# ---- the proof ----------------------------------------------------------------------------------------

def skeleton(text: str, kind: str, path: str) -> list:
    """The file without its comments, as comparable lines."""
    if kind == "python":
        try:
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
                    d = node.body[0]
                    if isinstance(d, ast.Expr) and isinstance(d.value, ast.Constant) and isinstance(d.value.value, str):
                        d.value.value = ""
            # One entry per token, without comments and layout, so that a difference has a place.
            docs = {n for a, b in doc_ranges(text) for n in range(a, b + 1)}
            toks = [f"{t.string}" for t in tokenize.generate_tokens(io.StringIO(text).readline)
                    if t.type not in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.ENDMARKER, tokenize.INDENT, tokenize.DEDENT)
                    and t.start[0] not in docs]
            return [hashlib.sha256(strip_empty_docs(ast.dump(tree)).encode()).hexdigest(), *toks]
        except (SyntaxError, ValueError, tokenize.TokenError):
            return ["does not parse", *[l.split("#")[0].rstrip() for l in text.split("\n") if l.split("#")[0].strip()]]
    layout = kind in ("yaml", "hash", "html")  # spaces mean something here
    lines: list = [[]]
    for what, t, _ in split(text, kind, path.endswith(("jsx", "tsx"))):
        if what == "com":
            t = "\n" if "\n" in t else " "
        if what == "str":
            lines[-1].append(t)
            continue
        for tok in re.findall(r"\n|[^\n]+" if layout else r"\n|\w+|[^\w\s]", t):
            if tok == "\n":
                lines.append([])
            else:
                lines[-1].append(tok)
    if layout:
        return [l for l in ("".join(x).rstrip() for x in lines) if l]
    return [" ".join(x) for x in lines if x]


def strip_empty_docs(dump: str) -> str:
    return re.sub(r"Expr\(value=Constant\(value=''(, kind=None)?\)\)(, )?", "", dump)


# ---- scope --------------------------------------------------------------------------------------------

def base_of(root: Path, given: str | None) -> tuple:
    if given:
        return git(root, "rev-parse", "--verify", given + "^{commit}").strip(), given
    head = git(root, "rev-parse", "HEAD", ok=True).strip()
    if not head:
        die("this repository has no commit yet: name the files")
    main = git(root, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", ok=True).strip()
    for ref in [main, "origin/main", "origin/master", "main", "master"]:
        if ref and git(root, "rev-parse", "-q", "--verify", ref + "^{commit}", ok=True).strip():
            b = git(root, "merge-base", ref, "HEAD", ok=True).strip()
            if b:
                return b, "uncommitted changes" if b == head else f"changes since {ref}"
    return head, "uncommitted changes"


def changed(root: Path, base: str) -> dict:
    """path -> (added line numbers, words that left the file)"""
    out: dict = {}
    path, new, old_words = "", 0, None
    for l in git(root, "-c", "core.quotepath=off", "diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", "--diff-filter=AM", base).split("\n"):
        if l.startswith("+++ "):
            path = l[6:]
            out[path] = (set(), set())
        elif l.startswith("@@"):
            m = re.search(r"\+(\d+)(?:,(\d+))?", l)
            new = int(m[1])
            if m[2] == "0":
                out[path][0].add(-new)  # only removed lines here: negative marks the place
        elif l.startswith("+") and path:
            out[path][0].add(new); new += 1
        elif l.startswith("-") and not l.startswith("--- ") and path:
            out[path][1].update(re.findall(r"[A-Za-z_]\w{3,}", l))
    for f in git(root, "ls-files", "-o", "--exclude-standard", "-z").split("\0"):
        if f:
            p = root / f
            out[f] = (set(range(1, len(read(p).split("\n")) + 1)), set())
    return out


def read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="surrogateescape")
    except (OSError, IsADirectoryError):
        return ""


def store() -> Path:
    return Path(tempfile.gettempdir()) / "prune-comments"


def states(root: Path) -> dict:
    """A hash of every file that differs from HEAD, to notice edits outside the scope."""
    names = git(root, "diff", "--name-only", "-z", "HEAD", ok=True).split("\0") + git(root, "ls-files", "-o", "--exclude-standard", "-z").split("\0")
    return {f: hashlib.sha256((root / f).read_bytes()).hexdigest() if (root / f).is_file() else "gone" for f in names if f}


def root_here() -> Path:
    p = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if p.returncode:
        die("not in a git repository")
    return Path(p.stdout.strip()).resolve()


def cmd_list(a) -> int:
    root = root_here()
    scope: dict = {}
    if a.paths:
        what = "every comment in " + ", ".join(a.paths)
        for p in a.paths:
            full = Path(p).resolve()
            if not full.exists() or (root != full and root not in full.parents):
                die(f"{p}: not in this repository")
            rel = str(full.relative_to(root))
            for f in git(root, "ls-files", "-co", "--exclude-standard", "-z", "--", rel).split("\0"):
                if f:
                    scope[f] = None
    else:
        base, what = base_of(root, a.base)
        scope = changed(root, base)
    unread, shown, fresh, files, total = [], 0, 0, {}, 0
    out = []
    for f in sorted(scope):
        text = read(root / f)
        kind = kind_of(f, text)
        if not kind:
            if text and not SKIP.search(f) and not f.endswith((".md", ".mdx", ".json", ".txt", ".csv", ".png", ".svg")):
                unread.append(f)
            continue
        files[f] = text
        lines = text.split("\n")
        rows = []
        plain = "".join(t for w, t, _ in split(text, kind) if w != "com") if kind != "python" else re.sub(r"#.*", "", text)
        for c in comments(text, kind, f):
            why = "all"
            if scope[f] is not None:
                added, gone = scope[f]
                span = range(c["first"], c["last"] + 1)
                lost = sorted(w for w in gone if re.search(rf"\b{re.escape(w)}\b", c["text"]) and not re.search(rf"\b{re.escape(w)}\b", plain))
                if any(n in added for n in span):
                    why = "new"
                    fresh += c["sort"] != "TOOL"
                elif lost:
                    why = f"older, names {', '.join(lost[:3])}, which the change removed"
                elif any(n in added or -n in added or -(n - 1) in added for n in range(c["first"] - 1, c["last"] + 7)):
                    why = "older, beside changed code"
                else:
                    continue
            at = f"{c['first']}" + (f"-{c['last']}" if c["last"] > c["first"] else "")
            words = " ".join(re.sub(r"\s+", " ", c["text"]).split())
            nxt = next((l.strip() for l in lines[c["last"]:c["last"] + 3] if l.strip()), "") if c["alone"] else ""
            tag = f" [{c['sort']}]" if c["sort"] else ""
            rows.append(f"  {at:<8}{'' if why == 'all' else why + ' '}{tag.strip()}{' ' if tag else ''}{words[:220]}"
                        + (f"\n          above: {nxt[:110]}" if nxt else ""))
        if rows:
            out.append(f + "\n" + "\n".join(rows))
            shown += len(rows)
    if not scope:
        print(f"nothing in scope ({what}): name files or a folder for a full pass")
        return 0
    if store().is_dir():
        for old in store().glob("*.json"):  # our own copies from earlier days
            if time.time() - old.stat().st_mtime > 7 * 86400:
                old.unlink()
    store().mkdir(mode=0o700, exist_ok=True)
    ident = hashlib.sha256(f"{root}{time.time()}".encode()).hexdigest()[:8]
    (store() / f"{ident}.json").write_text(json.dumps({"root": str(root), "files": files, "states": states(root)}))
    (store() / f"{ident}.json").chmod(0o600)
    print(f"scope: {what}, {len(files)} file(s), {shown} comment(s)" + ("" if a.paths else f", {fresh} added by the change"))
    print("\n".join(out))
    if unread:
        print(f"not read (language not known here): {', '.join(unread[:8])}")
    print(f"snapshot: {ident}")
    return 0


def cmd_check(a) -> int:
    f = store() / f"{a.id}.json"
    if not re.fullmatch(r"[0-9a-f]{8}", a.id) or not f.is_file():
        die(f"no snapshot {a.id}: run list first")
    d = json.loads(f.read_text())
    root, bad = Path(d["root"]), []
    gone = same = new = 0
    for name, old in d["files"].items():
        now = read(root / name)
        if now == old:
            continue
        kind = kind_of(name, old)
        a_, b_ = skeleton(old, kind, name), skeleton(now, kind, name)
        if a_ != b_:
            if b_[:1] == ["does not parse"] and a_[:1] != b_[:1]:
                bad.append(f"{name}: no longer parses")
            else:
                i = next((i for i, (x, y) in enumerate(zip(a_[1:] if kind == "python" else a_, b_[1:] if kind == "python" else b_)) if x != y), None)
                k = 1 if kind == "python" else 0
                was = " ".join(a_[k + i:k + i + (6 if k else 1)]) if i is not None else "the end of the file"
                is_ = " ".join(b_[k + i:k + i + (6 if k else 1)]) if i is not None else "different"
                bad.append(f"{name}: code changed, was: {was[:140]!r}, is: {is_[:140]!r}")
        ca, cb = comments(old, kind, name), comments(now, kind, name)
        ta, tb = [c["text"] for c in ca if c["sort"] == "TOOL"], [c["text"] for c in cb if c["sort"] == "TOOL"]
        for t in ta:
            if t in tb:
                tb.remove(t)
            else:
                bad.append(f"{name}: a comment that a tool reads is gone or changed: {t[:120]!r}")
        before, after = [c["text"] for c in ca], [c["text"] for c in cb]
        kept = sum(1 for t in before if t in after)
        gone += len(before) - kept
        new += len([t for t in after if t not in before])
        same += kept
    for name, h in states(root).items():
        if name not in d["files"] and d["states"].get(name) != h:
            bad.append(f"{name}: edited, but it was not in scope")
    for b in bad:
        print("WRONG  " + b)
    print(f"{gone} comment(s) removed or reworded, {new} new or reworded, {same} kept in the edited files")
    print("not proven: see above" if bad else "proven: only comments changed, and every comment a tool reads is still there")
    return 1 if bad else 0


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(prog="prune_comments.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list"); p.add_argument("paths", nargs="*"); p.add_argument("--base"); p.set_defaults(fn=cmd_list)
    p = sub.add_parser("check"); p.add_argument("id"); p.set_defaults(fn=cmd_check)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
