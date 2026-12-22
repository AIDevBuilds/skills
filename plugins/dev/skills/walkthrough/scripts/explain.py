#!/usr/bin/env python3
"""Check the line references of an explanation, and write it out as markdown or a static page.

  explain.py check 'src/auth.py:12=read_token' ...     every reference: PATH:LINE=TEXT ON THAT LINE
  explain.py render FILE.json [--trace TRACE.json] [--html] [--save SLUG [--replace]]
  explain.py stale docs/explanations/SLUG.md           cited files changed since it was written?

Run from inside the repository. A reference is right when TEXT is on that line. When it is not but
has one clear place in the file, `check` names the right line and `render` uses it; otherwise the
command fails and nothing is written. `render` prints markdown. --html writes a page to a new folder
under the system temp folder (no scripts, nothing from the network). Only --save writes in the
repository, to docs/explanations/. The JSON is described in references/shape.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

NEEDED = ("title", "answer", "steps")
FOLDER = "docs/explanations"
STAMP = re.compile(r"<!-- walkthrough commit=(\S+) files=(.*?) -->")
LANE, ROW, TOP = 150, 46, 56
MAX_PARTS = 8

CSS = """
:root{--bg:#fbfaf7;--card:#fff;--ink:#1b1b26;--soft:#5d5a6b;--line:#dedbe6;--mark:#5b4fe8;--mark-bg:#eeeffe}
@media (prefers-color-scheme:dark){:root{--bg:#141210;--card:#1c1916;--ink:#f0eae0;--soft:#a89e93;
--line:#3a3129;--mark:#a7a0f5;--mark-bg:#25213f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,sans-serif}
main{max-width:60rem;margin:0 auto;padding:2.5rem 1.25rem 4rem}h1{font-size:1.9rem;line-height:1.2;margin:0 0 .5rem}
h2{font-size:1.2rem;line-height:1.3;margin:2.25rem 0 .5rem}p{margin:.25rem 0;max-width:44rem}.soft{color:var(--soft)}
.answer{font-size:1.15rem;margin:1rem 0}code{font:.86em ui-monospace,monospace;overflow-wrap:anywhere}
ol,ul{margin:.25rem 0;padding-left:1.5rem;max-width:48rem}li{margin:.5rem 0}li code.at{color:var(--soft)}
.ran{color:var(--mark);font-size:.85rem;font-weight:600}figure{margin:1rem 0 1rem 50%;transform:translateX(-50%);width:max-content;max-width:calc(100vw - 2.5rem);overflow-x:auto;background:var(--card);
border:1px solid var(--line);border-radius:10px;padding:1rem}svg{display:block}svg text{font:12px system-ui,sans-serif;fill:var(--ink)}
.box{fill:var(--mark-bg);stroke:var(--mark)}.life{stroke:var(--line)}.edge{stroke:var(--soft);fill:none}.edge.on{stroke:var(--mark);stroke-width:2}
.head{fill:var(--soft)}.num{fill:var(--card);stroke:var(--soft)}
@media print{:root{--bg:#fff;--card:#fff;--ink:#111;--soft:#555;--line:#ccc;--mark:#3a2fb8;--mark-bg:#eee}
html{font-size:10pt}body{font-size:1rem}main{padding:0;max-width:none}li,figure{break-inside:avoid}h2{break-after:avoid}
figure{overflow:visible;width:auto;max-width:none;margin:1rem 0;transform:none}svg{max-width:100%;height:auto}}
"""


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def repo_root() -> Path:
    return Path(git("rev-parse", "--show-toplevel") or ".").resolve()


# --- references -----------------------------------------------------------------------------

def on_line(text: str, line: str) -> bool:
    """Whole words only, so `read` is not found in `thread`."""
    left = r"(?<!\w)" if re.match(r"\w", text) else ""
    right = r"(?!\w)" if re.search(r"\w$", text) else ""
    return re.search(left + re.escape(text) + right, line) is not None


def defines(text: str, line: str) -> bool:
    if not re.fullmatch(r"[\w$]+", text):
        return False
    name = re.escape(text)
    return re.search(rf"\b(def|class|function\*?|func|fn|const|let|var|type|interface|enum|struct|trait)\s+{name}(?!\w)"
                     rf"|^\s*{name}\s*(:[^=]+)?=(?!=)"
                     rf"|^\s*((public|private|protected|static|async|get|set|export)\s+)*{name}\s*\([^)]*\)[^;]*\{{\s*$",
                     line) is not None


def look(root: Path, at: str, text: str) -> tuple[str, str]:
    """('ok' | 'moved' | 'wrong', PATH:LINE or the reason)."""
    m = re.fullmatch(r"(.+?):(\d+)(?:-\d+)?", at or "")
    if not m or not (text or "").strip():
        return "wrong", "needs PATH:LINE and the text on that line"
    path, num = m.group(1), int(m.group(2))
    full = (root / path).resolve()
    if root != full and root not in full.parents:
        return "wrong", "outside the repository"
    try:
        lines = full.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "wrong", "no such file"
    if 1 <= num <= len(lines) and on_line(text, lines[num - 1]):
        return "ok", at
    hits = [i for i, line in enumerate(lines, 1) if on_line(text, line)]
    heads = [i for i in hits if defines(text, lines[i - 1])]
    best = heads if len(heads) == 1 else hits
    if len(best) == 1:
        return "moved", f"{path}:{best[0]}"
    if not hits:
        return "wrong", f"`{text}` is nowhere in the file"
    return "wrong", f"`{text}` is on lines {', '.join(map(str, hits[:8]))}; pick one"


def check(refs: list[str]) -> int:
    root, bad = repo_root(), 0
    for ref in refs:
        at, _, text = ref.partition("=")
        state, info = look(root, at, text)
        bad += state != "ok"
        if state != "ok":
            print(f"{state.upper():6} {at}={text} -> {info}")
    print(f"{len(refs) - bad} of {len(refs)} references are right")
    return 1 if bad else 0


# --- the explanation ------------------------------------------------------------------------

def pointed(data: dict) -> list[dict]:
    """Every object of the explanation that must carry a reference."""
    return [x for key in ("parts", "steps", "gotchas") for x in data.get(key) or []]


def file_of(at: str) -> str:
    return at.rsplit(":", 1)[0]


def load(path: str, root: Path) -> tuple[dict, list[str]]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        sys.exit(f"cannot read {path}: {exc}")
    gone = [k for k in NEEDED if not data.get(k)]
    if gone:
        sys.exit(f"missing: {', '.join(gone)}")
    wanted = {"steps": ("from", "to", "does"), "parts": ("name", "what"), "gotchas": ("text",)}
    for key, fields in wanted.items():
        for i, x in enumerate(data.get(key) or [], 1):
            gone = [k for k in (*fields, "at", "symbol") if not x.get(k)]
            if gone:
                sys.exit(f"{key[:-1]} {i} is missing: {', '.join(gone)}")
    if len(lanes(data)) > MAX_PARTS:
        sys.exit(f"{len(lanes(data))} parts in the flow; use at most {MAX_PARTS}, or split the question")
    fixed, wrong = [], []
    for x in pointed(data):
        state, info = look(root, x["at"], x["symbol"])
        if state == "moved":
            fixed.append(f"{x['at']} -> {info} ({x['symbol']})")
            x["at"] = info
        elif state == "wrong":
            wrong.append(f"{x['at']}={x['symbol']} -> {info}")
    if wrong:
        sys.exit("wrong references, nothing written:\n  " + "\n  ".join(wrong))
    return data, fixed


def mark(data: dict, trace_file: str) -> None:
    trace = json.loads(Path(trace_file).read_text(encoding="utf-8"))
    ran = {(f["file"], f["name"].split(".")[-1]) for f in trace["functions"]}
    data["traced"] = trace["command"]
    for s in data["steps"]:
        s["ran"] = (file_of(s["at"]), s["symbol"]) in ran


def lanes(data: dict) -> list[str]:
    return list(dict.fromkeys(n for s in data["steps"] for n in (s["from"], s["to"])))


def files(data: dict) -> list[str]:
    return sorted({file_of(x["at"]) for x in pointed(data)})


def state_of(root: Path, paths: list[str]) -> tuple[str, str]:
    commit = git("rev-parse", "--short=12", "HEAD")
    if not commit:
        return "none", "No commit to compare with."
    dirty = git("-C", str(root), "status", "--porcelain", "--", *paths)
    return commit, f"Describes commit {commit[:9]}" + (", plus uncommitted changes in the files it cites." if dirty else ".")


def md(data: dict, state: str) -> str:
    out = [f"# {data['title']}", "", f"{dt.date.today():%Y-%m-%d}. {state}", "", data["answer"], "", "## How it works", ""]
    if data.get("traced"):
        out += [f"Steps marked \"seen running\" were called during `{data['traced']}`; the others were read in the code.", ""]
    for i, s in enumerate(data["steps"], 1):
        ran = " Seen running." if s.get("ran") else ""
        out.append(f"{i}. **{s['from']} → {s['to']}:** {s['does']} (`{s['symbol']}`, `{s['at']}`){ran}")
    if data.get("gotchas"):
        out += ["", "## Watch out for", ""] + [f"- {g['text']} (`{g['at']}`)" for g in data["gotchas"]]
    if data.get("parts"):
        out += ["", "## Parts", ""] + [f"- **{p['name']}** (`{p['at']}`): {p['what']}" for p in data["parts"]]
    if data.get("unknown"):
        out += ["", "## Not settled by the code", ""] + [f"- {u}" for u in data["unknown"]]
    return "\n".join(out) + "\n"


def svg(data: dict) -> str:
    """Parts as columns, steps as numbered arrows from top to bottom."""
    names, steps = lanes(data), data["steps"]
    x = {n: i * LANE + LANE // 2 for i, n in enumerate(names)}
    w, h = len(names) * LANE + 40, TOP + len(steps) * ROW + 16
    out = [f'<svg role="img" aria-label="The numbered steps below, drawn between {len(names)} parts" width="{w}" '
           f'height="{h}" viewBox="0 0 {w} {h}"><defs><marker id="a" viewBox="0 0 8 8" refX="8" refY="4" '
           'markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto">'
           '<path class="head" d="M0 0L8 4L0 8z"/></marker></defs>']
    for n in names:
        short = n if len(n) <= 20 else n[:19] + "…"
        out.append(f'<line class="life" x1="{x[n]}" y1="40" x2="{x[n]}" y2="{h}"/><rect class="box" x="{x[n] - 69}" y="6" '
                   f'width="138" height="34" rx="6"/><text x="{x[n]}" y="27" text-anchor="middle">{escape(short)}</text>')
    for i, s in enumerate(steps, 1):
        y, a, b = TOP + i * ROW - 20, x[s["from"]], x[s["to"]]
        on = " on" if s.get("ran") else ""
        label = s["symbol"] if len(s["symbol"]) <= 20 else s["symbol"][:19] + "…"
        if a == b:
            path, tx, ty, anchor = f"M{a + 8} {y - 7}h22v14h-20", a + 36, y + 4, "start"
        else:  # over the first gap, so the label stays off the lines of the parts in between
            path, tx, ty, anchor = f"M{a} {y}L{b} {y}", a + (LANE / 2 if b > a else -LANE / 2), y - 6, "middle"
        out.append(f'<path class="edge{on}" marker-end="url(#a)" d="{path}"/><circle class="num" cx="{a}" cy="{y}" r="10"/>'
                   f'<text x="{a}" y="{y + 4}" text-anchor="middle">{i}</text>'
                   f'<text x="{tx}" y="{ty}" text-anchor="{anchor}">{escape(label)}</text>')
    return "".join(out) + "</svg>"


def rich(text: str) -> str:
    """Escape, then turn `code` into <code>."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text))


def html(data: dict, state: str) -> str:
    e = escape
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
           f"<title>{e(data['title'])}</title><style>{CSS}</style></head><body><main><h1>{e(data['title'])}</h1>"
           f"<p class=\"soft\">{dt.date.today():%Y-%m-%d}. {e(state)}</p><p class=\"answer\">{rich(data['answer'])}</p>"
           f"<h2>The flow</h2><figure>{svg(data)}</figure>"]
    if data.get("traced"):
        out.append("<p class=\"soft\">Steps marked \"seen running\" (thicker arrows) were called during "
                   f"<code>{e(data['traced'])}</code>; the others were read in the code.</p>")
    out.append("<h2>Step by step</h2><ol>")
    for s in data["steps"]:
        ran = ' <span class="ran">Seen running</span>' if s.get("ran") else ""
        out.append(f"<li><strong>{e(s['from'])} → {e(s['to'])}.</strong> {rich(s['does'])}{ran}<br>"
                   f"<code class=\"at\">{e(s['at'])}</code> <code>{e(s['symbol'])}</code></li>")
    out.append("</ol>")
    if data.get("gotchas"):
        out.append("<h2>Watch out for</h2><ul>" + "".join(
            f"<li>{rich(g['text'])}<br><code class=\"at\">{e(g['at'])}</code></li>" for g in data["gotchas"]) + "</ul>")
    if data.get("parts"):
        out.append("<h2>Parts</h2><ul>" + "".join(
            f"<li><strong>{e(p['name'])}.</strong> {rich(p['what'])}<br><code class=\"at\">{e(p['at'])}</code></li>"
            for p in data["parts"]) + "</ul>")
    if data.get("unknown"):
        out.append("<h2>Not settled by the code</h2><ul>" + "".join(f"<li>{rich(u)}</li>" for u in data["unknown"]) + "</ul>")
    return "".join(out) + "</main></body></html>\n"


def render(a: argparse.Namespace) -> int:
    root = repo_root()
    if a.save and not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.save):
        sys.exit("the name to save under uses a-z, 0-9 and dashes only")
    target = root / FOLDER / f"{a.save}.md"
    if a.save and target.exists() and not a.replace:
        sys.exit(f"{FOLDER}/{a.save}.md exists; ask before using --replace")
    data, fixed = load(a.json_file, root)
    if a.trace:
        mark(data, a.trace)
    commit, state = state_of(root, files(data))
    text = md(data, state)
    print(text)
    for f in fixed:
        print(f"corrected: {f}")
    print(f"references: all {len(pointed(data))} right" + (f", {len(fixed)} after correction" if fixed else ""))
    if a.html:
        out = Path(tempfile.mkdtemp(prefix="walkthrough-")) / "walkthrough.html"
        out.write_text(html(data, state), encoding="utf-8")
        print(f"html: {out}")
    if a.save:
        target.parent.mkdir(parents=True, exist_ok=True)
        stamp = f"\n<!-- walkthrough commit={commit} files={json.dumps(files(data))} -->\n"
        target.write_text(text + stamp, encoding="utf-8")
        print(f"saved: {FOLDER}/{a.save}.md")
    return 0


def stale(path: str) -> int:
    try:
        m = STAMP.search(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        sys.exit(f"cannot read {path}: {exc}")
    if not m:
        sys.exit("no walkthrough stamp in this file")
    commit, cited = m.group(1), json.loads(m.group(2))
    if commit.startswith("-") or not git("cat-file", "-t", commit):
        print(f"UNKNOWN: commit {commit} is not in this repository's history")
        return 1
    changed = git("-C", str(repo_root()), "diff", "--name-only", commit, "--", *cited).split()
    if changed:
        print(f"STALE: {len(changed)} of {len(cited)} cited files changed since {commit[:9]}:\n  " + "\n  ".join(changed))
        return 1
    print(f"CURRENT: none of the {len(cited)} cited files changed since {commit[:9]}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Check and write out an explanation of code.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check").add_argument("refs", nargs="+")
    r = sub.add_parser("render")
    r.add_argument("json_file")
    r.add_argument("--trace")
    r.add_argument("--html", action="store_true")
    r.add_argument("--save")
    r.add_argument("--replace", action="store_true")
    sub.add_parser("stale").add_argument("file")
    a = ap.parse_args()
    if a.cmd == "check":
        return check(a.refs)
    return render(a) if a.cmd == "render" else stale(a.file)


if __name__ == "__main__":
    sys.exit(main())
