"""The one-page summary at the top of restructure's report, for readers who do not read code.

The text comes from the "summary" object in the candidates JSON; the size, the confidence and the
"not estimated" line are written here, from measured numbers. check() refuses file names and code
in the text, and estimates of time in the parts that look ahead.
"""

from __future__ import annotations

import re
import sys
from html import escape as e

FIELDS = ("candidate", "headline", "problem", "impact", "do_nothing", "options", "risks", "decision", "to_confirm")
CODE = re.compile(r"`|\b[\w-]+/[\w./-]*\w\.\w+|\b[\w-]+\.(?:py|jsx?|tsx?|go|rs|java|kt|rb|php|cs|swift|vue|sql|md)\b"
                  r"|\b\w+_\w+\b|\w+\(\)")
DURATION = re.compile(r"\b(?:\d+|one|two|three|four|five|six|a|an|few|several|couple of)\s*(?:-|to)?\s*\d*\s*"
                      r"(?:person[- ])?(?:hours?|days?|weeks?|sprints?|months?|quarters?)\b", re.IGNORECASE)
SURE = {"strong": "High. The change history or the places that use this code show the cost.",
        "worth a look": "Medium. The code shows the problem; the history says little about how often it costs time.",
        "speculative": "Low. A reasonable idea that nothing measured supports yet."}
COST = ("Not estimated. The team adds this after a design is agreed; the size says how much code "
        "is involved, not how long it takes.")


def texts(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for v in value.values() for t in texts(v)]
    if isinstance(value, list):
        return [t for v in value for t in texts(v)]
    return []


def check(s: dict | None, titles: list[str]) -> dict:
    if not isinstance(s, dict):
        sys.exit("the summary is missing: a report with candidates needs one (see references/summary.md)")
    gone = [k for k in FIELDS if not s.get(k)]
    if gone:
        sys.exit(f"the summary is missing: {', '.join(gone)}")
    if s["candidate"] not in titles:
        sys.exit("summary.candidate must be the title of one of the candidates")
    for key, wanted in (("impact", {"who", "what"}), ("options", {"name", "gives", "costs"}),
                        ("risks", {"risk", "answer"})):
        if not isinstance(s[key], list) or not all(isinstance(r, dict) and all(r.get(w) for w in wanted) for r in s[key]):
            sys.exit(f"summary.{key} must be a list of objects with {', '.join(sorted(wanted))}")
    if not isinstance(s["to_confirm"], list):
        sys.exit("summary.to_confirm must be a list")
    if len(s["options"]) < 2 or not s["options"][0]["name"].lower().startswith("do nothing"):
        sys.exit('summary.options must start with "Do nothing" and offer at least one more')
    if sum(1 for o in s["options"] if o.get("recommended") is True) != 1:
        sys.exit("exactly one summary option must have \"recommended\": true")
    for key in FIELDS[1:]:
        for t in texts(s[key]):
            hit = CODE.search(t)
            if hit:
                sys.exit(f"summary.{key} names code ({hit.group(0)!r}); say it in words a non-developer knows")
            hit = DURATION.search(t) if key in ("options", "risks", "decision") else None
            if hit:
                sys.exit(f"summary.{key} estimates time ({hit.group(0)!r}); leave estimates to the team")
    return s


def size(c: dict) -> list[tuple[str, str]]:
    ev = c["evidence"]
    users, tests = len(ev["importers"]), len(ev["tests"])
    return [("Code files to reshape", str(len(ev["files"]))), ("Places in the code that use it", str(users)),
            ("Changes made to it", str(ev["commits"])), ("Test files covering it directly", str(tests))]


def md(s: dict, c: dict) -> list[str]:
    out = ["## Summary for decision makers", "", f"**{s['headline']}**", "", s["problem"], "",
           f"**Decision needed.** {s['decision']}", "", "**Who it affects**", ""]
    out += [f"- {r['who']}: {r['what']}" for r in s["impact"]]
    out += ["", f"**If we do nothing.** {s['do_nothing']}", "", "| Option | What it gives | What it costs |", "|---|---|---|"]
    out += [f"| {o['name']}{' (recommended)' if o.get('recommended') else ''} | {o['gives']} | {o['costs']} |".replace("\n", " ")
            for o in s["options"]]
    out += ["", "| Risk | How it is kept small |", "|---|---|"]
    out += [f"| {r['risk']} | {r['answer']} |".replace("\n", " ") for r in s["risks"]]
    out += ["", "**Size** (" + c["evidence"]["window"] + "): " + "; ".join(f"{k.lower()}: {v}" for k, v in size(c)) + ".", "",
            f"**Time and cost.** {COST}", "", f"**How sure we are.** {SURE[c['strength']]}", "",
            "**Still to confirm**", ""]
    return out + [f"- {t}" for t in s["to_confirm"]] + ["", "---", "", "# For developers", ""]


def html(s: dict, c: dict) -> str:
    li = "".join
    pick = "<span> Recommended</span>"
    options = li(f"<tr><th scope='row'>{e(o['name'])}{pick if o.get('recommended') else ''}</th>"
                 f"<td data-label='Gives'>{e(o['gives'])}</td><td data-label='Costs'>{e(o['costs'])}</td></tr>" for o in s["options"])
    risks = li(f"<tr><th scope=\"row\">{e(r['risk'])}</th><td>{e(r['answer'])}</td></tr>" for r in s["risks"])
    return ("<section class=\"summary\"><h2>Summary for decision makers</h2>"
            f"<p class=\"headline\">{e(s['headline'])}</p><p>{e(s['problem'])}</p>"
            f"<div class=\"adr\"><strong>Decision needed.</strong> {e(s['decision'])}</div><h3>Who it affects</h3><ul>"
            + li(f"<li><strong>{e(r['who'])}:</strong> {e(r['what'])}</li>" for r in s["impact"])
            + f"</ul><h3>If we do nothing</h3><p>{e(s['do_nothing'])}</p>"
            "<h3>Options</h3><div class=\"wide\"><table><thead><tr><th>Option</th><th>What it gives</th>"
            f"<th>What it costs</th></tr></thead><tbody>{options}</tbody></table></div>"
            "<h3>Risks</h3><div class=\"wide\"><table><thead><tr><th>Risk</th><th>How it is kept small</th></tr></thead>"
            f"<tbody>{risks}</tbody></table></div><h3>Size</h3><dl>"
            + li(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in size(c))
            + f"</dl><p class=\"soft\">Measured over {e(c['evidence']['window'])}.</p>"
            f"<h3>Time and cost</h3><p>{e(COST)}</p><h3>How sure we are</h3><p>{e(SURE[c['strength']])}</p>"
            "<h3>Still to confirm</h3><ul>" + li(f"<li>{e(t)}</li>" for t in s["to_confirm"]) + "</ul></section>"
            "<h2 class=\"devs\">For developers</h2>")
