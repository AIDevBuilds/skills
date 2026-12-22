#!/usr/bin/env python3
"""Turn restructure's candidates into a markdown report and a static HTML page.

  report.py CANDIDATES.json [--days 180] [--out DIR]

Run from inside the repository. For every candidate it measures the evidence itself (survey.py),
so no number in the report comes from the JSON. A "strong" candidate whose numbers do not back it
is lowered to "worth a look", and the report says so. Writes report.md and report.html to a new
folder under the system temp folder, never inside the repository, and prints both paths.
The page has no scripts and loads nothing from the network.

The JSON (see references/candidates.md):
  {"scope": "...", "candidates": [{"title", "strength", "files", "problem", "proposal", "gain",
    "if_deleted", "adr", "old_tests", "before", "after"}], "looked_at": ["..."],
   "summary": {...}}   for decision makers, see references/summary.md; needed with any candidate
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import tempfile
from html import escape
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import summary  # noqa: E402
import survey  # noqa: E402

STRENGTHS = ["strong", "worth a look", "speculative"]
NEEDED = ("title", "strength", "files", "problem", "proposal", "gain", "if_deleted")
BOX_W, BOX_H, GAP_X, GAP_Y = 216, 34, 56, 14

CSS = """
:root{--bg:#fbfaf7;--card:#fff;--ink:#1b1b26;--soft:#5d5a6b;--line:#dedbe6;--mark:#5b4fe8;--mark-bg:#eeeffe}
@media (prefers-color-scheme:dark){:root{--bg:#141210;--card:#1c1916;--ink:#f0eae0;--soft:#a89e93;
--line:#3a3129;--mark:#a7a0f5;--mark-bg:#25213f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,sans-serif}
main{max-width:60rem;margin:0 auto;padding:2.5rem 1.25rem 4rem}h1{font-size:1.9rem;line-height:1.2;margin:0 0 .5rem}
h2{font-size:1.3rem;line-height:1.3;margin:0}h3{font-size:.95rem;margin:1.25rem 0 .25rem}p{margin:.25rem 0}
.soft{color:var(--soft)}article{background:var(--card);border:1px solid var(--line);border-radius:10px;
padding:1.5rem;margin:1.5rem 0}.strength{font-size:.85rem;color:var(--mark);font-weight:600}
code{font:.88em ui-monospace,monospace;overflow-wrap:anywhere}ul{margin:.25rem 0;padding-left:1.2rem}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(9rem,1fr));gap:.75rem;margin:1rem 0}
dt{font-size:.85rem;color:var(--soft)}dd{margin:0;font-size:1.35rem;font-weight:600;font-variant-numeric:tabular-nums}
.pair{display:grid;gap:1.25rem;margin-top:1.25rem}
figure{margin:0;min-width:0;overflow-x:auto}svg{display:block}figcaption{font-size:.85rem;color:var(--soft)}.adr{border:1px solid var(--mark);
border-radius:8px;padding:.6rem .9rem;margin-top:1rem}svg text{font:12px ui-monospace,monospace;fill:var(--ink)}
.box{fill:var(--bg);stroke:var(--line)}.box.on{fill:var(--mark-bg);stroke:var(--mark)}
.summary{margin:1.5rem 0 3rem}.headline{font-size:1.25rem;line-height:1.4;font-weight:600;margin:.75rem 0}
.summary p,.summary li{max-width:44rem}.wide{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{text-align:left;vertical-align:top;padding:.55rem .75rem .55rem 0;border-bottom:1px solid var(--line);font-size:.95rem}
thead th{font-size:.85rem;color:var(--soft);font-weight:400}tbody th{width:28%}th span{display:block;color:var(--mark);font-size:.85rem}
@media (max-width:40rem){thead{display:none}tbody tr{display:block;padding:.6rem 0;border-bottom:1px solid var(--line)}
tbody th,tbody td{display:block;width:auto;padding:.1rem 0;border:0}td[data-label]::before{content:attr(data-label) ": ";color:var(--soft)}}
@media print{:root{--bg:#fff;--card:#fff;--ink:#111;--soft:#555;--line:#ccc;--mark:#3a2fb8;--mark-bg:#eee}
html{font-size:9.5pt}body{font-size:1rem;line-height:1.4}main{padding:0;max-width:none}h1{font-size:15pt}.summary{margin:.5rem 0}h3{margin:.6rem 0 .1rem}
.headline{font-size:12pt;margin:.3rem 0}.summary p,.summary li{max-width:none}dl{margin:.3rem 0}th,td{padding:.25rem .5rem .25rem 0}
.devs{break-before:page}h3{break-after:avoid}figure,tr{break-inside:avoid}}
.edge{stroke:var(--soft);fill:none}.head{fill:var(--soft)}
"""


def check(data: dict) -> list[dict]:
    cands = data.get("candidates")
    if not isinstance(cands, list):
        sys.exit("candidates must be a list")
    for i, c in enumerate(cands, 1):
        gone = [k for k in NEEDED if not c.get(k)]
        if gone:
            sys.exit(f"candidate {i} is missing: {', '.join(gone)}")
        if c["strength"] not in STRENGTHS:
            sys.exit(f"candidate {i}: strength must be one of {', '.join(STRENGTHS)}")
        for side in ("before", "after"):
            for edge in (c.get(side) or {}).get("edges", []):
                if len(edge) != 2:
                    sys.exit(f"candidate {i}: each edge in {side} is [from, to]")
    return cands


def backed(ev: dict) -> bool:
    """A strong candidate needs friction the history or the callers show."""
    return ev["commits_together"] >= 3 or len(ev["importers"]) >= 3


def measure(root: str, cands: list[dict], days: int) -> list[dict]:
    out = []
    for c in cands:
        ev = survey.evidence(root, c["files"], days)
        c = {**c, "evidence": ev, "lowered": c["strength"] == "strong" and not backed(ev)}
        if c["lowered"]:
            c["strength"] = "worth a look"
        out.append(c)
    # most evidence first within each strength; never the order the model wrote them in
    out.sort(key=lambda c: (STRENGTHS.index(c["strength"]), -c["evidence"]["commits_together"],
                            -len(c["evidence"]["importers"])))
    return out


def numbers(ev: dict) -> list[tuple[str, str]]:
    return [("Commits touching it", str(ev["commits"])),
            ("Commits changing 2+ of its files", str(ev["commits_together"])),
            ("Files in a typical such commit", f"{ev['files_per_change']:g}"),
            ("Files importing it", str(len(ev["importers"]))),
            ("Test files importing it", str(len(ev["tests"])))]


def ranks(nodes: list[str], edges: list[list[str]]) -> dict[str, int]:
    rank = {n: 0 for n in nodes}
    for _ in range(len(nodes)):  # longest path; the bound stops cycles
        moved = False
        for a, b in edges:
            if a != b and rank[b] < rank[a] + 1 < len(nodes):
                rank[b], moved = rank[a] + 1, True
        if not moved:
            break
    return {n: sorted(set(rank.values())).index(r) for n, r in rank.items()}


def svg(graph: dict, marked: set[str], label: str, ident: str) -> str:
    edges = graph.get("edges", [])
    nodes = list(dict.fromkeys([*graph.get("nodes", []), *(n for e in edges for n in e)]))
    if not nodes:
        return ""
    rank, row, pos = ranks(nodes, edges), {}, {}
    for n in nodes:
        r = rank[n]
        pos[n] = (r * (BOX_W + GAP_X) + 4, row.get(r, 0) * (BOX_H + GAP_Y) + 4)
        row[r] = row.get(r, 0) + 1
    w = (max(rank.values()) + 1) * (BOX_W + GAP_X) - GAP_X + 8
    h = max(row.values()) * (BOX_H + GAP_Y) - GAP_Y + 8
    parts = [f'<svg role="img" aria-label="{escape(label, True)}" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
             f'<defs><marker id="{ident}" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="7" markerHeight="7" '
             f'orient="auto"><path class="head" d="M0 0L8 4L0 8z"/></marker></defs>']
    for a, b in edges:
        if a == b:
            continue
        x1, y1 = pos[a][0] + BOX_W, pos[a][1] + BOX_H / 2
        x2, y2 = pos[b][0], pos[b][1] + BOX_H / 2
        if x2 < x1:  # same column or backwards: leave from the left side
            x1, bend = pos[a][0], pos[b][0] - GAP_X / 2
            d = f"M{x1} {y1}C{bend} {y1} {bend} {y2} {x2} {y2}"
        else:
            mid = (x1 + x2) / 2
            d = f"M{x1} {y1}C{mid} {y1} {mid} {y2} {x2} {y2}"
        parts.append(f'<path class="edge" marker-end="url(#{ident})" d="{d}"/>')
    for n in nodes:
        x, y = pos[n]
        short = n if len(n) <= 28 else "…" + n[-27:]
        on = " on" if n in marked else ""
        parts.append(f'<rect class="box{on}" x="{x}" y="{y}" width="{BOX_W}" height="{BOX_H}" rx="6"/>'
                     f'<text x="{x + BOX_W / 2}" y="{y + 21}" text-anchor="middle">{escape(short)}</text>')
    return "".join(parts) + "</svg>"


def chosen(data: dict, cands: list[dict]) -> dict:
    return next(c for c in cands if c["title"] == data["summary"]["candidate"])


def md(data: dict, cands: list[dict], repo: str, when: str) -> str:
    out = [f"# Restructure report: {repo}", "", f"{when}. Scope: {data.get('scope') or 'whole repository'}.", ""]
    if not cands:
        out += ["No candidate held up. " + "; ".join(data.get("looked_at") or []), ""]
    else:
        out += summary.md(data["summary"], chosen(data, cands))
    for i, c in enumerate(cands, 1):
        ev = c["evidence"]
        out += [f"## {i}. {c['title']} ({c['strength']})", ""]
        if c["lowered"]:
            out += ["Lowered from strong: the history and importers do not back it.", ""]
        out += ["Files: " + ", ".join(f"`{f}`" for f in c["files"]), "",
                "| " + " | ".join(k for k, _ in numbers(ev)) + " |", "|" + "---|" * 5,
                "| " + " | ".join(v for _, v in numbers(ev)) + " |", "", f"Measured over {ev['window']}.", "",
                f"**Problem.** {c['problem']}", "", f"**Proposal.** {c['proposal']}", "",
                f"**What gets easier.** {c['gain']}", "", f"**If it were deleted.** {c['if_deleted']}", ""]
        if c.get("adr"):
            out += [f"**Goes against** `{c['adr'].get('file')}`: {c['adr'].get('conflict')}", ""]
        if c.get("old_tests"):
            out += ["**Tests it would replace:** " + ", ".join(f"`{t}`" for t in c["old_tests"]), ""]
        for side in ("before", "after"):
            g = c.get(side) or {}
            if g.get("edges"):
                out += [f"{side.capitalize()}: " + "; ".join(f"`{a}` → `{b}`" for a, b in g["edges"]), ""]
    return "\n".join(out)


def html(data: dict, cands: list[dict], repo: str, when: str) -> str:
    e = escape
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
           f"<title>Restructure report: {e(repo)}</title><style>{CSS}</style></head><body><main>"
           f"<h1>Where {e(repo)} is hard to change</h1><p class=\"soft\">{e(when)}. Scope: "
           f"{e(data.get('scope') or 'whole repository')}.</p>"]
    if not cands:
        out.append("<p>No candidate held up. " + e("; ".join(data.get("looked_at") or [])) + "</p>")
    else:
        out.append(summary.html(data["summary"], chosen(data, cands)))
    for i, c in enumerate(cands, 1):
        ev, files = c["evidence"], set(c["files"])
        note = " (lowered from strong: the history and importers do not back it)" if c["lowered"] else ""
        out.append(f"<article><h2>{i}. {e(c['title'])}</h2><p class=\"strength\">{e(c['strength'].capitalize())}{note}</p>"
                   "<p>" + ", ".join(f"<code>{e(f)}</code>" for f in c["files"]) + "</p><dl>"
                   + "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in numbers(ev))
                   + f"</dl><p class=\"soft\">Measured over {e(ev['window'])}.</p>")
        for head, key in (("Problem", "problem"), ("Proposal", "proposal"), ("What gets easier", "gain"),
                          ("If it were deleted", "if_deleted")):
            out.append(f"<h3>{head}</h3><p>{e(c[key])}</p>")
        if c.get("adr"):
            out.append(f"<p class=\"adr\"><strong>Goes against</strong> <code>{e(str(c['adr'].get('file')))}</code>: "
                       f"{e(str(c['adr'].get('conflict')))}</p>")
        if c.get("old_tests"):
            out.append("<h3>Tests it would replace</h3><ul>"
                       + "".join(f"<li><code>{e(t)}</code></li>" for t in c["old_tests"]) + "</ul>")
        figs = []
        for side in ("before", "after"):
            old = set((c.get("before") or {}).get("nodes", [])) | {n for x in (c.get("before") or {}).get("edges", []) for n in x}
            g = c.get(side) or {}
            names = set(g.get("nodes", [])) | {n for x in g.get("edges", []) for n in x}
            marked = files & names if side == "before" else names - old
            pic = svg(g, marked, f"Modules {side} the change", f"a{i}{side}")
            if pic:
                cap = "Before (its files marked)" if side == "before" else "After (new modules marked)"
                figs.append(f"<figure><figcaption>{cap}</figcaption>{pic}</figure>")
        if figs:
            out.append('<div class="pair">' + "".join(figs) + "</div>")
        out.append("</article>")
    return "".join(out) + "</main></body></html>\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Render restructure's report.")
    ap.add_argument("json_file")
    ap.add_argument("--days", type=int, default=180)
    ap.add_argument("--out")
    a = ap.parse_args()
    root = os.path.realpath(survey.repo_root())
    try:
        data = json.loads(Path(a.json_file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        sys.exit(f"cannot read {a.json_file}: {exc}")
    cands = check(data)
    if cands:
        summary.check(data.get("summary"), [c["title"] for c in cands])
    cands = measure(root, cands, a.days)
    now = dt.datetime.now()
    if a.out:
        out = Path(a.out).resolve()
        if out == Path(root) or Path(root) in out.parents:
            sys.exit("the report is not written inside the repository; choose another folder")
        out.mkdir(parents=True, exist_ok=True)
    else:
        out = Path(tempfile.mkdtemp(prefix=f"restructure-{now:%Y%m%d-%H%M}-"))
    repo, when = os.path.basename(root), f"{now:%Y-%m-%d}"
    (out / "report.md").write_text(md(data, cands, repo, when), encoding="utf-8")
    (out / "report.html").write_text(html(data, cands, repo, when), encoding="utf-8")
    for i, c in enumerate(cands, 1):
        ev = c["evidence"]
        print(f"{i}. {c['title']} [{c['strength']}{', lowered from strong' if c['lowered'] else ''}] "
              f"{ev['commits_together']} commits changed 2+ of its files; {len(ev['importers'])} importers")
    print(f"markdown: {out / 'report.md'}\nhtml: {out / 'report.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
