#!/usr/bin/env python3
"""Holds a documentation page against the repository it describes.

  docsmith.py check <page>... [--style]        links, paths, scripts, names and counts; runs nothing from the page
  docsmith.py commands <page>                  the shell commands the page gives its readers, numbered
  docsmith.py try <page> --pick 1,3-5 [--serve 4] [--timeout 100]   run those, in order, in a clean
                                               temporary copy; --serve names the ones that keep running, such as a server

WRONG is certain; LOOK needs a person or the code. `check` exits 1 when anything is WRONG.
`try` copies the files git knows or would add, so a file git ignores is missing there, as it is for a
new reader. It uses an empty home folder and leaves out the environment, but it is not a sandbox:
only run commands the user has agreed to. Standard library only.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote

SHELL = {"", "sh", "bash", "shell", "zsh", "console", "shell-session", "terminal"}
RUNNERS = {"python", "python3", "node", "bash", "sh", "zsh", "ruby", "deno", "tsx", "ts-node", "source", "."}
NPM_BUILTIN = set("install i ci add remove uninstall update exec dlx create init link publish version pack audit "
                  "outdated config cache login whoami view info why list ls prune dedupe import help set global up "
                  "approve-builds rebuild fund doctor npx x bin root workspaces workspace self-update".split())
UNITS = set("ms seconds second minutes minute hours hour days day weeks week months month years year bytes kb mb gb px "
            "pixels percent times characters chars lines words columns people steps cores spaces retries "
            "for of to in on at and or by".split())
NUMBERS = "two three four five six seven eight nine ten eleven twelve".split()
SOMEONE = {"you", "me", "user", "username", "name", "yourname", "your-name", "runner", "node", "app", "someone"}
STYLE = [
    ("W3", r"\b(simply|easily|obviously|of course)\b|\bjust (?=[a-z])", "drop the word that tells the reader it is easy"),
    ("W4", r"\b(leverage|utili[sz]e|seamless(ly)?|robust|powerful|cutting-edge|blazing(ly)?|comprehensive)\b", "say what it does instead"),
    ("W9", r"\b(e\.g\.|i\.e\.|etc\.?|via)(?=\W|$)", "write it out: for example, that is, and the rest by name, through"),
    ("W10", r"\u2014", "use a comma, a colon or a new sentence"),
    ("W14", r"\[(here|click here|this|link|this link|this page|read more)\]\(", "link the name of the thing"),
    ("W6", r"\b(will be|is being|has been|are being) \w+ed\b", "say who does it, in the present"),
]


def die(msg: str, code: int = 2):
    print(f"docsmith: {msg}", file=sys.stderr)
    raise SystemExit(code)


def git(root: Path, *a: str, ok: bool = False) -> str:
    p = subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    if p.returncode and not ok:
        die(p.stderr.strip() or f"git {a[0]} failed")
    return p.stdout


def repo_of(page: Path) -> Path:
    if not page.is_file():
        die(f"no such file: {page}")
    out = git(page.resolve().parent, "rev-parse", "--show-toplevel", ok=True).strip()
    if not out:
        die(f"{page} is not in a git repository")
    return Path(out).resolve()


class Page:
    """The page split into prose lines and fenced blocks, with line numbers."""

    def __init__(self, path: Path):
        self.path = path.resolve()
        self.prose, self.blocks, self.anchors = [], [], set()
        fence, comment, seen = None, False, {}
        lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        front = lines[:1] == ["---"]
        for n, line in enumerate(lines, 1):
            if front:
                front = n == 1 or line.strip() != "---"
                continue
            m = re.match(r"\s*(?:>\s*)?(`{3,}|~{3,})\s*([\w-]*)", line)
            if fence:
                if m and m[1][0] == fence[0] and len(m[1]) >= len(fence) and not m[2]:
                    fence = None
                else:
                    self.blocks[-1][1].append((n, line))
                continue
            if m and not comment:
                fence = m[1]
                self.blocks.append((m[2].lower(), []))
                continue
            if comment or "<!--" in line:
                comment = "-->" not in line[line.find("<!--") if "<!--" in line else 0:]
                continue
            self.prose.append((n, line))
            h = re.match(r"#{1,6}\s+(.*?)\s*#*$", line)
            if h:
                s = slug(h[1])
                k = seen.get(s, 0)
                seen[s] = k + 1
                self.anchors.add(f"{s}-{k}" if k else s)
            self.anchors.update(re.findall(r"""<\w+[^>]*\b(?:id|name)=["']([^"']+)""", line))


def slug(heading: str) -> str:
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    t = re.sub(r"<[^>]+>", "", t).replace("`", "").lower()
    return re.sub(r"[^\w\- ]", "", t).strip().replace(" ", "-")


class Repo:
    def __init__(self, root: Path):
        self.root = root
        self.files = [f for f in git(root, "ls-files", "-co", "--exclude-standard", "-z").split("\0") if f]
        self.known = set(self.files)
        self.folders = {str(p) for f in self.files for p in Path(f).parents if str(p) != "."}
        self.names: dict = {}
        for f in self.files:
            self.names.setdefault(Path(f).name, []).append(f)

    def state(self, p: Path) -> str:
        """ok, case, ignored, missing or outside. Names are compared exactly, also on a disk that does not."""
        try:
            rel = os.path.relpath(os.path.normpath(p), self.root)
        except ValueError:
            return "outside"
        if rel == ".":
            return "ok"
        if rel.startswith(".."):
            return "outside"
        if rel in self.known or rel in self.folders:
            return "ok"
        low = rel.lower()
        if any(f.lower() == low for f in self.known | self.folders):
            return "case"
        return "ignored" if (self.root / rel).exists() else "missing"

    def in_code(self, word: str) -> bool:
        p = subprocess.run(["git", "-C", str(self.root), "grep", "-qwF", "--untracked", "-e", word, "--", ".",
                            ":(exclude)*.md", ":(exclude)*.mdx", ":(exclude)*.rst"], capture_output=True)
        return p.returncode == 0

    def scripts(self, folders: list) -> tuple:
        """npm scripts and make targets in these folders; None where there is no such file."""
        npm, make = None, None
        for d in folders:
            f = d / "package.json"
            if f.is_file():
                try:
                    npm = (npm or set()) | set(json.loads(f.read_text()).get("scripts", {}))
                except (ValueError, AttributeError):
                    pass
                if (d / "server.js").is_file():
                    npm = (npm or set()) | {"start"}
            for name in ("Makefile", "makefile", "GNUmakefile"):
                if name in (os.listdir(d) if d.is_dir() else ()):
                    text = (d / name).read_text(errors="replace")
                    make = (make or set()) | set(re.findall(r"^([\w./-]+)\s*:(?!=)", text, re.M))
                    make |= {t for l in re.findall(r"^([\w./ -]+):(?!=)", text, re.M) for t in l.split()}
                    if re.search(r"^-?include\b|^[^#\t]*%.*:", text, re.M):
                        make = None
        return npm, make


def commands_of(page: Page) -> list:
    """[(line, command)]: joined over backslashes and heredocs; output lines of a console block left out."""
    found = []
    for lang, lines in page.blocks:
        if lang not in SHELL:
            continue
        prompted = any(re.match(r"\s*[$%] ", l) for _, l in lines)
        if lang == "" and not prompted and not all(looks_like_command(l) for _, l in lines if l.strip()):
            continue
        cur, start, end = "", 0, None
        for n, line in lines:
            if end:
                cur += "\n" + line
                if line.strip() == end:
                    found.append((start, cur)); cur, end = "", None
                continue
            if not cur:
                if prompted and not re.match(r"\s*[$%] ", line):
                    continue
                line = re.sub(r"^\s*[$%] ", "", line)
                if not line.strip() or line.lstrip().startswith("#") or line.lstrip().startswith("/"):
                    continue
                start = n
            cur += line.strip() if not cur else "\n" + line.strip()
            here = re.search(r"<<-?\s*['\"]?(\w+)", cur)
            if here:
                end = here[1]
            elif not cur.endswith("\\"):
                found.append((start, cur)); cur = ""
        if cur:
            found.append((start, cur))
    return found


def looks_like_command(line: str) -> bool:
    w = line.strip().split(" ")[0]
    return bool(re.fullmatch(r"\$|#.*|\./[\w./-]+|npm|npx|yarn|pnpm|node|python3?|pip3?|uv|poetry|make|git|gh|docker|cargo|go|"
                             r"brew|apt(-get)?|curl|cd|cp|mkdir|export|bash|sh|source|bundle|rails|dotnet|mvn|gradle", w))


def words(cmd: str) -> list:
    """The simple commands in a line, each as a list of words."""
    out = []
    for part in re.split(r"&&|\|\||[;|\n]", re.sub(r"\\\n", " ", cmd.split("<<")[0])):
        try:
            w = shlex.split(part, comments=True)
        except ValueError:
            w = part.split()
        while w and re.match(r"\w+=", w[0]):
            w = w[1:]
        if w:
            out.append(w)
    return out


def placeholder(t: str) -> bool:
    return bool(re.search(r"[<>*{}$\u2026]|\.\.\.|://|^~|^-|YOUR|path/to|\bfoo\b|\bexample\.(com|org|net)", t))


def check_page(page: Page, repo: Repo, style: bool) -> list:
    out = []
    here, root = page.path.parent, repo.root

    def say(level: str, n: int, msg: str):
        if (level, n, msg) not in out:
            out.append((level, n, msg))

    def other(name: str) -> str:
        hits = repo.names.get(Path(name).name, [])
        hits = difflib.get_close_matches(name, hits, 1, 0) or difflib.get_close_matches(name, repo.files, 1, 0.8)
        return f" (there is {hits[0]})" if hits else ""

    def judge(n: int, shown: str, bases: list, level: str):
        states = [repo.state(b / shown) for b in bases]
        if "ok" in states or all(s == "outside" for s in states):
            return
        if "case" in states:
            say("WRONG", n, f"{shown}: the name differs in upper or lower case, which breaks on GitHub and Linux")
        elif "ignored" in states:
            say("LOOK", n, f"{shown}: exists here, but git ignores it, so a new reader does not have it")
        else:
            say(level, n, f"{shown}: no such file{other(shown)}")

    links = re.compile(r"""\]\(\s*<?([^)\s>]+)>?(?:\s+["'(][^)]*)?\)|^\s*\[[^\]]+\]:\s+<?(\S+?)>?(?:\s|$)|\b(?:src|href)=["']([^"']+)""")
    external, heading, licence = 0, "", []
    made = {Path(w[-1]).name for _, c in commands_of(page) for w in words(c) if w[0] in ("cp", "mv", "touch") and len(w) > 1}
    for n, line in page.prose:
        if line.startswith("#"):
            heading = line.lower()
        bare = re.sub(r"(`+)(.+?)\1", "", line)
        for m in links.finditer(bare):
            target = next(g for g in m.groups() if g)
            if re.match(r"[a-z][\w+.-]*:|//", target, re.I):
                external += 1
                continue
            path, _, anchor = unquote(target).partition("#")
            path = path.split("?")[0]
            if path.startswith("/") or placeholder(path):
                say("LOOK", n, f"link {target}: resolved by the site, not checked here")
                continue
            dest = (here / path) if path else page.path
            if path:
                s = repo.state(dest)
                if s == "missing" and not Path(path).suffix and any(repo.state(here / (path.rstrip("/") + e)) == "ok" for e in (".md", ".mdx")):
                    continue
                judge(n, path, [here], "WRONG")
                if s != "ok":
                    continue
            if anchor and dest.suffix.lower() in (".md", ".mdx") and dest.is_file():
                if anchor.lower() not in (page if dest == page.path else Page(dest)).anchors and not re.match(r"L\d", anchor):
                    say("WRONG", n, f"link {target}: no heading gives #{anchor}")
        for m in re.finditer(r"(?<!`)`([^`]+)`(?!`)", line):
            t = m[1].strip()
            if re.fullmatch(r"[A-Z][A-Z0-9]*(_[A-Z0-9]+)+(=.*)?", t):
                name = t.split("=")[0]
                if not repo.in_code(name):
                    say("LOOK", n, f"{name}: named here, but nowhere in the code")
                continue
            ran = words(t)
            if ran and (len(ran[0]) > 1) and looks_like_command(ran[0][0]):
                # "there is no `npm start`" is a true sentence: only a person can tell.
                denied = re.search(r"\b(no|not|never|instead of|removed|old)\b|n't\b", line, re.I)
                tell = (lambda lv, at, msg: say("LOOK" if denied else lv, at, msg))
                check_command(n, t, [root, here], repo, tell, lambda at, s, b, lv: judge(at, s, b, "LOOK" if denied else lv))
                continue
            if placeholder(t) or " " in t or t.startswith("/"):
                continue
            t = re.sub(r":\d+(-\d+)?$", "", t)
            first = t.lstrip("./").split("/")[0]
            if "/" in t.rstrip("/") and (first in repo.folders or t.startswith("./") or re.search(r"\.\w{1,5}$", t)):
                judge(n, t, [root, here], "LOOK")
            elif re.fullmatch(r"[\w.-]+\.(py|js|mjs|ts|tsx|jsx|sh|rb|go|rs|json|ya?ml|toml|sql|css|html|md|cfg|ini|txt|xml|conf)", t) and t not in repo.names and t not in made:
                here_only = any((b / t).exists() for b in (root, here))
                say("LOOK", n, f"{t}: " + ("exists here, but git ignores it, so a new reader does not have it" if here_only
                                           else "no file has this name"))
        text = re.sub(r"`[^`]*`|\]\([^)]*\)", " ", line)
        for m in re.finditer(rf"\b(\d[\d,]*|{'|'.join(NUMBERS)})\s+((?:[a-z-]+\s+)?[a-z-]+s)\b", text, re.I):
            if not (set(m[2].lower().split()) & UNITS) and not re.match(r"(is|was|has|does)\b", m[2].split()[-1]):
                say("LOOK", n, f"count \"{m[0]}\": hold it against the code")
        if "licen" in heading:
            licence += [(n, x) for x in re.findall(r"\b(MIT|Apache|GPL|AGPL|LGPL|BSD|MPL|ISC)\b", line)]
        personal(n, line, say)
        if style:
            for rule, pat, why in STYLE:
                hit = re.search(pat, line if rule == "W14" else text, re.I)
                if hit:
                    say("STYLE", n, f"{rule} \"{hit[0].strip()}\": {why}")
    for lang, lines in page.blocks:
        for n, line in lines:
            personal(n, line, say)
    check_licence(licence, repo, say)
    bases = [root, here]
    for n, cmd in commands_of(page):
        check_command(n, cmd, bases, repo, say, judge)
    out.sort(key=lambda x: (["WRONG", "LOOK", "STYLE"].index(x[0]), x[1]))
    if external:
        out.append(("NOTE", 0, f"{external} link(s) to other sites, not opened"))
    return out


def nearest(name: str, have: set) -> str:
    if len(have) <= 6:
        return f"it has: {', '.join(sorted(have)) or 'none'}"
    return f"it has {len(have)}, nearest: {', '.join(difflib.get_close_matches(name, sorted(have), 3, 0)) or 'none'}"


def personal(n: int, line: str, say):
    m = re.search(r"(?:/Users/|/home/|[A-Z]:\\Users\\)([\w.-]+)", line)
    if m and m[1].lower() not in SOMEONE:
        say("WRONG", n, f"{m[0]}: a path on one person's machine")


def check_licence(said: list, repo: Repo, say):
    """Wrong only when the licence section never names the licence in the file: it may also name others."""
    file = next((f for f in repo.files if re.fullmatch(r"(LICEN[SC]E|COPYING)(\.\w+)?", f, re.I)), None)
    if not said:
        return
    if not file:
        say("LOOK", said[0][0], f"says {said[0][1]}, but the repository has no licence file")
        return
    head = (repo.root / file).read_text(errors="replace")[:1500]
    marks = {"MIT": "MIT License|Permission is hereby granted, free", "Apache": "Apache License", "GPL": "GENERAL PUBLIC", "AGPL": "AFFERO",
             "LGPL": "LESSER", "BSD": "Redistribution and use", "MPL": "Mozilla Public", "ISC": "ISC License|Permission to use, copy"}
    if not any(re.search(marks[x], head, re.I) for _, x in said):
        say("WRONG", said[0][0], f"says {said[0][1]}, but {file} is a different licence")


def check_command(n: int, cmd: str, bases: list, repo: Repo, say, judge):
    """Check one command against the repository. `bases` grows with every cd, so later lines resolve."""
    for w in words(cmd):
        name = w[0]
        if name == "cd" and len(w) > 1 and not placeholder(w[1]):
            new = [b / w[1] for b in bases if (b / w[1]).is_dir()]
            bases.extend(b for b in new if b not in bases)
            continue
        if name in ("npm", "yarn", "pnpm", "bun") and len(w) > 1:
            if any(x in ("--prefix", "-C", "--cwd", "--filter", "-w", "--workspace", "-F") for x in w):
                continue
            args = [x for x in w[1:] if not x.startswith("-")]
            script = args[1] if args[:1] in (["run"], ["run-script"]) and len(args) > 1 else args[0] if args else ""
            short = {"t": "test"}.get(script, script)
            if not short or placeholder(short) or (args[0] not in ("run", "run-script") and (short in NPM_BUILTIN or name == "bun")):
                continue
            if name == "npm" and args[0] not in ("run", "run-script") and short not in ("start", "test", "stop", "restart"):
                continue
            have = repo.scripts(bases)[0]
            if have is None:
                say("WRONG", n, f"`{' '.join(w)}`: there is no package.json here")
            elif short not in have:
                say("WRONG", n, f"`{' '.join(w)}`: package.json has no \"{short}\" script ({nearest(short, have)})")
        elif name == "make":
            if "-C" in w or "-f" in w:
                continue
            have = repo.scripts(bases)[1]
            for t in (x for x in w[1:] if not x.startswith("-") and "=" not in x and not placeholder(x)):
                if have is not None and t not in have:
                    say("WRONG", n, f"`{' '.join(w)}`: the Makefile has no target \"{t}\"")
        file = name if name.startswith("./") else next((x for x in w[1:] if not x.startswith("-")), None) if name in RUNNERS else None
        if not file or placeholder(file) or "-c" in w or "-e" in w or "-m" in w or file.startswith("/"):
            continue
        if not (name.startswith("./") or "/" in file or "." in file):
            continue
        if re.search(r"(^|/)(\.?venv|node_modules|dist|build|target|bin)/", file):
            continue
        judge(n, file, bases, "WRONG")
        real = next((b / file for b in bases if (b / file).is_file()), None)
        if real:
            for flag in {x.split("=")[0] for x in w if re.match(r"--[a-z]", x)} - {"--help", "--version"}:
                if flag not in real.read_text(errors="replace") and not repo.in_code(flag) and not repo.in_code(f'"{flag[2:]}"'):
                    say("LOOK", n, f"{file} {flag}: the option is nowhere in the code")


def cmd_check(a) -> int:
    wrong = 0
    for name in a.pages:
        page = Path(name)
        repo = Repo(repo_of(page))
        found = check_page(Page(page), repo, a.style)
        print(name)
        same: dict = {}
        for level, n, msg in found:
            same.setdefault((level, msg), []).append(n)
        for (level, msg), at in same.items():
            print(f"  {level:<6}{f'line ' + ', '.join(map(str, at)) + ': ' if at[0] else ''}{msg}")
        count = {k: sum(f[0] == k for f in same) for k in ("WRONG", "LOOK", "STYLE")}
        wrong += count["WRONG"]
        print(f"  {count['WRONG']} wrong, {count['LOOK']} to look at" + (f", {count['STYLE']} style" if a.style else ""))
    return 1 if wrong else 0


# What a command can do beyond the copy. "never" is refused by `try` whatever was picked.
RISKS = [
    ("never", r"\bsudo\b|\bgit\s+push\b|\b(npm|yarn|pnpm|cargo|poetry|uv)\s+publish\b|\btwine\b|\bgh\s+(pr|release|repo|issue)\b|"
              r"\b(kubectl|terraform|helm|aws|gcloud|az|heroku|vercel|netlify|fly|wrangler)\b|\brm\s+-\w*[rf]\w*\s+(/|~|\$HOME)|"
              r"\bdeploy\b|\bdd\s+if=|\bmkfs|\bshutdown\b"),
    ("fetches", r"\b(npm|yarn|pnpm|bun)\s+(i|install|ci|add|create|init)\b|\b(npx|bunx|dlx)\b|\bpip3?\s+install|\buv\s+(sync|add|pip)|"
                r"\bpoetry\s+install|\bbundle\s+install|\bcargo\s+(build|install|run|test)|\bgo\s+(get|install|mod)|\b(curl|wget)\b|"
                r"\bgit\s+clone|\bdocker\b"),
    ("this machine", r"\bbrew\b|\bapt(-get)?\b|\bdocker\b|\s-g\b|--global\b|\bcrontab\b|\blaunchctl\b|\bsystemctl\b|\bdropdb\b|\bcreatedb\b|\bpsql\b"),
    ("runs a script: read it first", r"^(\./|(bash|sh|source)\s+(?!-c)[\w./]+\.sh\b)"),
    ("deletes", r"\brm\b|\bclean\b|\bprune\b"),
]


def risks(cmd: str) -> list:
    return [k for k, p in RISKS if re.search(p, cmd)]


def own_clone(cmds: list, root: Path) -> set:
    """Numbers of `git clone <this repo>` and the `cd` after it: the copy stands in for them."""
    url = git(root, "remote", "get-url", "origin", ok=True).strip()
    names = {root.name, re.sub(r"\.git$", "", url.rstrip("/").split("/")[-1].split(":")[-1])} - {""}
    done = set()
    for i, (_, c) in enumerate(cmds, 1):
        parts = words(c)
        if parts and parts[0][:2] == ["git", "clone"]:
            into = [x for x in parts[0][2:] if not x.startswith("-")]
            target = re.sub(r"\.git$", "", into[0].rstrip("/").split("/")[-1]) if into else ""
            if target in names or (into and placeholder(into[0].replace("://", ""))):
                if all(p[0] in ("git", "cd") for p in parts):
                    done.add(i)
                names.add(into[1] if len(into) > 1 else target)
        elif len(parts) == 1 and parts[0][0] == "cd" and (i - 1) in done and parts[0][-1].strip("/") in names:
            done.add(i)
    return done


def cmd_commands(a) -> int:
    page = Path(a.page)
    root = repo_of(page)
    cmds = commands_of(Page(page))
    done = own_clone(cmds, root)
    for i, (n, c) in enumerate(cmds, 1):
        notes = ["the copy stands in for this"] if i in done else risks(c)
        if placeholder(re.sub(r"\w+://\S+|\$\w+|\$\(|[<>]{1,2}\s*[\w./]|\*", "", c)) and i not in done:
            notes = notes + ["has a placeholder"]
        print(f"{i:>3}  line {n}: {c}" + (f"    [{', '.join(notes)}]" if notes else ""))
    print(f"{len(cmds)} command(s)" if cmds else "no shell commands on this page")
    return 0


def picked(spec: str, top: int) -> list:
    out = []
    for part in spec.split(","):
        m = re.fullmatch(r"\s*(\d+)(?:-(\d+))?\s*", part)
        if not m or not 1 <= int(m[1]) <= int(m[2] or m[1]) <= top:
            die(f"--pick {spec}: give numbers from 1 to {top}, such as 1,3-5")
        out += range(int(m[1]), int(m[2] or m[1]) + 1)
    return sorted(set(out))


def end(p: subprocess.Popen):
    """Stop a command and everything it left running."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
        except (ProcessLookupError, PermissionError):
            break
        time.sleep(0.2)
    p.wait()


def cmd_try(a) -> int:
    page = Path(a.page)
    root = repo_of(page)
    repo = Repo(root)
    cmds = commands_of(Page(page))
    if not cmds:
        die("no shell commands on this page")
    done, pick = own_clone(cmds, root), picked(a.pick, len(cmds))
    serve = picked(a.serve, len(cmds)) if a.serve else []
    pick = sorted(set(pick + serve))
    for i in pick:
        if "never" in risks(cmds[i - 1][1]) and i not in done:
            die(f"{i} is not run here: {cmds[i - 1][1]!r} acts outside the copy (admin rights, publishing or a live service)")
    base = Path(tempfile.mkdtemp(prefix="docsmith-")).resolve()
    running = []  # (number, process, log file) of what --serve started

    def stopped(*_):
        raise SystemExit(130)
    signal.signal(signal.SIGTERM, stopped)
    signal.signal(signal.SIGINT, stopped)
    try:
        copy, home = base / root.name, base / "home"
        home.mkdir()
        for f in repo.files:
            src = root / f
            if src.is_symlink() or src.is_file():
                (copy / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, copy / f, follow_symlinks=False)
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "LC_ALL", "SHELL", "TERM", "SYSTEMROOT")}
        env.update(HOME=str(home), TMPDIR=str(base), CI="1", GIT_CONFIG_NOSYSTEM="1")
        who = ["-c", "user.name=docsmith", "-c", "user.email=docsmith@localhost"]
        for g in (["init", "-q"], ["add", "-A"], [*who, "commit", "-q", "--no-verify", "--allow-empty", "-m", "copy"]):
            subprocess.run(["git", "-C", str(copy), *g], env=env, capture_output=True)
        new = git(root, "ls-files", "-o", "--exclude-standard").split("\n")[:-1]
        print(f"a clean copy with {len(repo.files)} file(s), an empty home folder")
        if new:
            print(f"note: {len(new)} of them not committed yet ({', '.join(new[:3])}): a reader has them only after a commit")
        keep = base / "state"
        cwd, saved = str(copy), ""
        for i in pick:
            n, c = cmds[i - 1]
            print(f"\n[{i}] line {n}: {c}", flush=True)
            if i in done:
                print("    done by the copy")
                continue
            # One shell per command, with the folder and exported variables handed on to the next.
            script = f"{saved}\ncd {shlex.quote(cwd)}\n{c}\n__c=$?\n{{ pwd; export -p; }} > {shlex.quote(str(keep))}\nexit $__c\n"
            t0, out = time.time(), base / f"out-{i}"
            with open(out, "w") as log:
                p = subprocess.Popen(["bash", "-c", script], env=env, cwd=copy, stdin=subprocess.DEVNULL, stdout=log,
                                     stderr=subprocess.STDOUT, start_new_session=True)
            running.append((i, p, out))
            rc = None
            if i in serve:  # ready once it has printed something and stayed up for a second
                while time.time() - t0 < 15 and p.poll() is None and not out.stat().st_size:
                    time.sleep(0.1)
                time.sleep(1)
                rc = p.poll()
            else:
                try:
                    rc = p.wait(a.timeout)
                except subprocess.TimeoutExpired:
                    pass
            lines = out.read_text(errors="replace").replace(str(base), "<temp>").strip().splitlines()
            print("\n".join("    " + l[:300] for l in lines[-15:]))
            if rc is None and i in serve:
                print("    running; it stays up for the commands after it")
                continue
            end(p)
            running.pop()
            if rc is None:
                print(f"    STILL RUNNING after {a.timeout}s, stopped. If it is a server, name it with --serve {i}.")
                rc = "none"
            else:
                print(f"    exit {rc}, {time.time() - t0:.1f}s")
            if rc:
                left = [str(x) for x in pick if x > i]
                print(f"\nFAILED at {i}." + (f" Not run: {', '.join(left)}." if left else ""))
                return 1
            if keep.exists():
                first, _, rest = keep.read_text(errors="replace").partition("\n")
                cwd, saved = first, rest
        for i, p, out in running:
            if p.poll() is not None:
                print(f"\nFAILED: {i} stopped by itself with exit {p.returncode}")
                return 1
            said = out.read_text(errors="replace").strip().splitlines()[-5:]
            print(f"\n[{i}] was still up at the end. Its last output:\n" + "\n".join("    " + l[:300] for l in said))
        print("\neverything picked was run")
        return 0
    finally:
        for _, p, _ in running:
            end(p)
        shutil.rmtree(base, ignore_errors=True)


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(prog="docsmith.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check"); p.add_argument("pages", nargs="+"); p.add_argument("--style", action="store_true"); p.set_defaults(fn=cmd_check)
    p = sub.add_parser("commands"); p.add_argument("page"); p.set_defaults(fn=cmd_commands)
    p = sub.add_parser("try"); p.add_argument("page"); p.add_argument("--pick", required=True)
    p.add_argument("--serve")
    p.add_argument("--timeout", type=int, default=100); p.set_defaults(fn=cmd_try)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
