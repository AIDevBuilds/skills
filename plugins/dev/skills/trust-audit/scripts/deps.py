#!/usr/bin/env python3
"""Checks the packages in a repository's lockfiles. Installs nothing, runs no package code.

  deps.py [--base REF]     packages this branch or working tree adds or changes (default base: main or master)
  deps.py --all            every package: known vulnerabilities; the direct ones get every check
     --offline             compare the lockfiles only, send nothing
     --private '@acme/*'   more names that must never be sent (repeat for more)
     --json                the findings as JSON

Without --offline, the names and versions of public packages go to the OSV database, the npm registry and
PyPI. Packages from a private registry, a git link or a folder are never sent; the report lists them.

Exit code: 0 no HIGH finding, 1 at least one HIGH, 2 wrong usage, 3 something could not be checked and
nothing HIGH was found, so this is not a clean result. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from fnmatch import fnmatch
from pathlib import Path
from urllib.parse import quote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lockfiles  # noqa: E402
from lockfiles import Package  # noqa: E402

RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
NEW_DAYS, FRESH_DAYS = 30, 3
MAX_LOOKUPS, MAX_ADVISORIES = 150, 80
POPULAR = {
    "npm": set("""react react-dom next vue angular svelte express fastify koa lodash underscore axios node-fetch got request chalk
commander yargs minimist dotenv cross-env rimraf glob mkdirp fs-extra debug moment dayjs date-fns uuid nanoid typescript ts-node tsx
eslint prettier jest vitest mocha chai sinon webpack rollup vite esbuild babel parcel tailwindcss postcss autoprefixer sass
styled-components redux zustand mobx rxjs jquery bootstrap socket.io ws cors helmet body-parser cookie-parser jsonwebtoken bcrypt
bcryptjs passport mongoose mongodb mysql mysql2 pg redis ioredis sequelize typeorm prisma knex graphql apollo-server zod joi yup ajv
puppeteer playwright cheerio jsdom sharp multer nodemailer winston pino morgan nodemon pm2 concurrently husky lint-staged semver
inquirer ora classnames clsx immer three d3 chart.js electron openai stripe firebase aws-sdk discord.js colors color-convert
ansi-styles strip-ansi supports-color ms qs form-data follow-redirects event-stream ua-parser-js coa rc""".split()),
    "PyPI": set("""requests urllib3 numpy pandas scipy matplotlib scikit-learn tensorflow torch keras flask django fastapi starlette uvicorn
gunicorn pydantic sqlalchemy alembic psycopg2 psycopg2-binary pymysql pymongo redis celery boto3 botocore awscli click typer rich
tqdm pytest tox black ruff flake8 mypy pylint isort jinja2 markupsafe pyyaml toml tomli python-dotenv python-dateutil pytz six
setuptools wheel pip virtualenv poetry cryptography pyjwt passlib bcrypt paramiko beautifulsoup4 lxml scrapy selenium playwright
pillow opencv-python httpx aiohttp websockets openai anthropic langchain transformers tiktoken streamlit gradio jupyter notebook
ipython colorama certifi charset-normalizer idna attrs packaging typing-extensions protobuf grpcio google-auth""".split()),
}
COPYLEFT = re.compile(r"\b(?:A?GPL|SSPL|BUSL|CC-BY-NC|Commons-Clause|Elastic|UNLICENSED|PolyForm)", re.I)


def git(*args: str) -> str:
    p = subprocess.run(["git", *args], capture_output=True, text=True, errors="replace")
    if p.returncode:
        raise ValueError(p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "git failed")
    return p.stdout


def base_ref(given: str | None) -> str:
    names = [given] if given else ["origin/HEAD", "origin/main", "origin/master", "main", "master"]
    for n in names:
        try:
            return git("merge-base", n, "HEAD").strip()
        except ValueError:
            continue
    raise ValueError(f"cannot find the base {given or '(main or master)'}: name one with --base, or use --all")


def fetch(url: str, body: dict | None = None):
    """The JSON at `url`; None when it does not exist. Raises OSError when it cannot be reached."""
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json", "User-Agent": "trust-audit"})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if attempt == 2 or exc.code < 500 and exc.code != 429:
                raise OSError(f"{urlsplit(url).hostname} answered {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            if attempt == 2:
                raise OSError(f"{urlsplit(url).hostname}: {getattr(exc, 'reason', exc)}") from exc
        time.sleep(1)


class Report:
    def __init__(self):
        self.findings: list[dict] = []
        self.gaps: list[str] = []  # not checked, and it matters for the result
        self.notes: list[str] = []

    def add(self, level: str, p: Package, what: str, do: str) -> None:
        self.findings.append({"level": level, "package": p.name, "version": p.version, "ecosystem": p.eco,
                              "direct": p.direct, "dev": p.dev, "files": p.files, "what": what, "do": do})


# ---------------------------------------------------------------- what the lockfile itself shows

def distance(a: str, b: str) -> int:
    """Edits between two names; swapping two neighbours counts as one."""
    rows = [list(range(len(b) + 1))]
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            best = min(rows[-1][j] + 1, row[-1] + 1, rows[-1][j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                best = min(best, rows[-2][j - 2] + 1)
            row.append(best)
        rows.append(row)
    return rows[-1][-1]


def looks_like(p: Package, known: set) -> str:
    """A well-known name that this one could be mistaken for."""
    name = p.name.split("/")[-1] if p.name.startswith("@") else p.name
    if p.name in POPULAR[p.eco] or p.name in known or len(name) < 4 or p.name.startswith("@"):
        return ""
    flat = re.sub(r"[-_.]", "", name)
    for other in sorted(POPULAR[p.eco] | {k for k in known if not k.startswith("@")}):
        if len(other) < 4 or other == name:
            continue
        if flat == re.sub(r"[-_.]", "", other) or (abs(len(other) - len(name)) < 2 and len(other) > 4 and distance(name, other) == 1):
            return other
    return ""


def compare(new: dict, old: dict, r: Report) -> list[Package]:
    """The added or changed packages; findings that need no network."""
    before = {p.key: p for p in old.values()}
    changed = []
    for key, p in new.items():
        was = before.get(key)
        if was is None:
            changed.append(p)
            entries(p, p.seen, r)
            continue
        fresh = [x for x in p.seen if x not in was.seen]
        known = {h for _, sums in was.seen for h in sums.split()}
        if known and set(p.files) & set(was.files) and any(sums and not set(sums.split()) & known for _, sums in fresh):
            r.add("HIGH", p, "same version, but the lockfile now expects other contents (the checksum changed)",
                  "Find out why before installing: a published version never changes.")
        entries(p, [x for x in fresh if x[0] not in {s for s, _ in was.seen}], r)
        if {urlsplit(s).hostname for s, _ in fresh} - {urlsplit(s).hostname for s, _ in was.seen}:
            changed.append(p)
    return changed


def entries(p: Package, pairs: list, r: Report) -> None:
    """Checks the recorded addresses, and that all copies of one version expect the same contents."""
    for source in sorted({s for s, _ in pairs}):
        address(p, source, r)
    if p.eco == "npm" and len({h for _, sums in pairs for h in sums.split() if h.startswith("sha512-")}) > 1:
        r.add("HIGH", p, "the lockfile expects different contents for the same version in different places",
              "Find out why before installing: a published version has one checksum.")


def address(p: Package, source: str, r: Report) -> None:
    u = urlsplit(source)
    if u.scheme == "http" and u.hostname not in ("localhost", "127.0.0.1"):
        r.add("HIGH", p, "is downloaded over http, so anyone on the way can swap it", "Use the https address.")
    if p.eco == "npm" and u.hostname in lockfiles.NPM_HOSTS and "/-/" in u.path:
        served = u.path.split("/-/")[0].strip("/").replace("%2f", "/").replace("%2F", "/")
        if served != p.name:
            r.add("HIGH", p, f"the lockfile downloads another package under this name: {served}",
                  "Do not install. Restore the lockfile and make it again from package.json.")
        elif p.version and u.path.endswith(".tgz") and not u.path.endswith(f"-{p.version.split('+')[0]}.tgz"):
            r.add("HIGH", p, f"the lockfile downloads another version than it names: {u.path.rsplit('/', 1)[1]}",
                  "Do not install. Restore the lockfile and make it again from package.json.")
    elif source and not p.public and "git" in u.scheme + source[:4] and not re.search(r"#[0-9a-f]{40}$", source):
        r.add("MEDIUM", p, "comes from a git link that is not fixed to a commit", "Name the full commit in the link.")


# ---------------------------------------------------------------- lookups

def numbers(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v.split("-")[0].split("+")[0])[:4])


def nearest_fix(p: Package, advisory: dict) -> str:
    fixes = [e["fixed"] for a in advisory.get("affected") or [] if (a.get("package") or {}).get("name", "").lower() == p.name.lower()
             for g in a.get("ranges") or [] if g.get("type") != "GIT" for e in g.get("events") or [] if "fixed" in e]
    later = sorted((f for f in fixes if numbers(f) > numbers(p.version)), key=numbers)
    return later[0] if later else ""


def usable(p: Package, to: str) -> str:
    """The first version from `to` on, within its major version, that its authors have not withdrawn."""
    try:
        if p.eco == "npm":
            versions = (fetch("https://registry.npmjs.org/" + quote(p.name, safe="@")) or {}).get("versions") or {}
            gone = {v for v, d in versions.items() if d.get("deprecated")}
        else:
            versions = (fetch(f"https://pypi.org/pypi/{quote(p.name)}/json") or {}).get("releases") or {}
            gone = {v for v, files in versions.items() if not files or all(f.get("yanked") for f in files)}
    except OSError:
        return to
    if to not in gone:
        return to
    plain = [v for v in versions if re.fullmatch(r"[\d.]+", v) and v not in gone and numbers(v)[:1] == numbers(to)[:1] and numbers(v) > numbers(to)]
    return min(plain, key=numbers) if plain else to


def step(old: str, new: str) -> str:
    a, b = (numbers(old) + (0, 0, 0))[:3], (numbers(new) + (0, 0, 0))[:3]
    return "major, may break things" if a[0] != b[0] else "minor" if a[1] != b[1] else "patch"


def advisories(packages: list[Package], r: Report) -> None:
    ids: dict = {}
    for i in range(0, len(packages), 500):
        part = packages[i:i + 500]
        body = {"queries": [{"package": {"ecosystem": p.eco, "name": p.name}, "version": p.version} for p in part]}
        got = fetch("https://api.osv.dev/v1/querybatch", body)
        results = (got or {}).get("results") or []
        if len(results) != len(part):
            raise OSError("api.osv.dev sent an answer that does not fit the question")
        for p, res in zip(part, results):
            for v in (res or {}).get("vulns") or []:
                ids.setdefault(v["id"], []).append(p)
    details = {}
    with ThreadPoolExecutor(8) as pool:
        some = sorted(ids)[:MAX_ADVISORIES]
        for i, d in zip(some, pool.map(lambda x: fetch(f"https://api.osv.dev/v1/vulns/{quote(x)}"), some)):
            details[i] = d or {}
    if len(ids) > MAX_ADVISORIES:
        r.gaps.append(f"{len(ids) - MAX_ADVISORIES} of {len(ids)} advisories were not read in detail (their level is not known)")
    per: dict = {}
    for i, ps in ids.items():
        for p in ps:
            per.setdefault(p.key, (p, []))[1].append(i)
    for p, found in per.values():
        rows, seen = [], set()
        for i in sorted(found):
            d = details.get(i) or {}
            names = {i, *(d.get("aliases") or [])}
            if d.get("withdrawn") or names & seen:
                continue
            seen |= names
            level = str((d.get("database_specific") or {}).get("severity") or "").upper()
            bad = i.startswith("MAL-")
            rows.append(("HIGH" if bad or level in ("HIGH", "CRITICAL") else "MEDIUM", i, bad, d.get("summary") or "no summary", nearest_fix(p, d)))
        if not rows:
            continue
        rows.sort(key=lambda x: RANK[x[0]])
        if any(x[2] for x in rows):
            r.add("HIGH", p, f"is listed as MALWARE ({rows[0][1]})", "Do not install. If it was installed, treat that machine's secrets as stolen.")
            continue
        fixes = [x[4] for x in rows]
        text = "; ".join(f"{x[1]} {x[3][:90]}" for x in rows[:3]) + (f"; and {len(rows) - 3} more" if len(rows) > 3 else "")
        if all(fixes):
            to = usable(p, max(fixes, key=numbers))
            do = f"Go to {to} ({step(p.version, to)})." + ("" if p.direct else " It is not a direct dependency: update the package that brings it in, or add an override.")
        else:
            do = "No fixed version for all of them: look for a replacement, or check whether the affected part is used."
        r.add(rows[0][0], p, f"{len(rows)} known vulnerabilit{'y' if len(rows) == 1 else 'ies'}: {text}", do)


def age(stamp: str) -> float | None:
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(re.sub(r"(\.\d+)?Z$", "+00:00", stamp))).total_seconds() / 86400
    except (ValueError, TypeError):
        return None


def licence_of(x) -> str:
    x = x.get("type") if isinstance(x, dict) else x
    return x.strip() if isinstance(x, str) and len(x.strip()) < 60 else ""


def facts(p: Package, before: str) -> dict | None:
    """What the registry says about this version: ages in days, install script, licence, withdrawn or not."""
    if p.eco == "npm":
        d = fetch("https://registry.npmjs.org/" + quote(p.name, safe="@"))
        if d is None:
            return None
        v, w = (d.get("versions") or {}).get(p.version), (d.get("versions") or {}).get(before) or {}
        times = d.get("time") or {}

        def script(x):
            s = (x or {}).get("scripts") or {}
            return next((s[k] for k in ("preinstall", "install", "postinstall") if s.get(k)), "")
        return {"known": v is not None, "first": age(times.get("created")), "this": age(times.get(p.version)), "script": script(v),
                "script_before": script(w), "licence": licence_of((v or {}).get("license")), "licence_before": licence_of(w.get("license")),
                "gone": str((v or {}).get("deprecated") or "")}
    d = fetch(f"https://pypi.org/pypi/{quote(p.name)}/json")
    if d is None:
        return None
    files = (d.get("releases") or {}).get(p.version)
    stamps = sorted(f["upload_time_iso_8601"] for fs in (d.get("releases") or {}).values() for f in fs)
    this = fetch(f"https://pypi.org/pypi/{quote(p.name)}/{quote(p.version)}/json") or {}
    info = this.get("info") or {}
    return {"known": files is not None, "first": age(stamps[0]) if stamps else None,
            "this": age(min(f["upload_time_iso_8601"] for f in files)) if files else None,
            "script": "it is built on install (no wheel)" if files and not any(f.get("packagetype") == "bdist_wheel" for f in files) else "",
            "script_before": "", "licence": licence_of(info.get("license_expression") or info.get("license")), "licence_before": "",
            "gone": ("withdrawn by its authors: " + str(info.get("yanked_reason") or "no reason given")) if info.get("yanked") else ""}


def judge(p: Package, f: dict | None, before: str, twin: str, r: Report) -> None:
    if f is None:
        r.add("MEDIUM", p, "does not exist on the public registry, although the lockfile says it comes from there",
              "If it is your own package, anyone could publish one with this name: fix the registry setting or claim the name.")
        return
    if not f["known"]:
        r.add("HIGH", p, "this version is no longer on the registry; versions are often removed because they were harmful",
              "Find out why it was removed, and choose another version.")
        return
    young = f["first"] is not None and f["first"] < NEW_DAYS
    script = f["script"] if not before or not f["script_before"] else ""
    if p.eco == "npm":
        runs = f"runs a script when it is installed (`{script[:80]}`)" if script else ""
    else:
        runs = script
    if twin:
        strong = young or bool(runs)
        r.add("HIGH" if strong else "MEDIUM", p, f"its name is almost `{twin}`" + (f"; first published {f['first']:.0f} days ago" if young else "")
              + (f"; {runs}" if runs else ""), f"Check that `{twin}` was not meant.")
    elif young:
        r.add("HIGH" if runs else "MEDIUM", p, f"the package first appeared {f['first']:.0f} days ago" + (f" and {runs}" if runs else ""),
              "Read its source and who publishes it, or wait.")
    elif runs and p.eco == "npm":
        r.add("MEDIUM" if before else "LOW", p, ("this version is the first one that " if before else "") + runs,
              "Read the script. `npm install --ignore-scripts` leaves it out if the package works without.")
    if not young and f["this"] is not None and f["this"] < FRESH_DAYS:
        r.add("LOW", p, f"this version is {max(0, f['this']) * 24:.0f} hours old", "Wait a few days: harmful releases are mostly found quickly.")
    if f["gone"]:
        r.add("LOW", p, f"marked as no longer supported: {f['gone'][:140]}", "Move to what its authors suggest.")
    if f["licence_before"] and f["licence"] and f["licence"] != f["licence_before"]:
        r.add("MEDIUM" if COPYLEFT.search(f["licence"]) else "LOW", p, f"the licence changed from {f['licence_before']} to {f['licence']}",
              "Check that you may still use it this way.")
    elif not before and COPYLEFT.search(f["licence"]):
        r.add("LOW", p, f"its licence is {f['licence']}, which puts conditions on your own code or use", "Check that you may use it this way.")


# ---------------------------------------------------------------- the run

def load(paths: list[str], at: str | None, r: Report | None) -> dict:
    found = []
    for path in paths:
        try:
            text = git("show", f"{at}:{path}") if at else Path(path).read_text(encoding="utf-8")
            got, notes = lockfiles.read(path, text)
        except (OSError, ValueError) as exc:
            if r:
                r.gaps.append(str(exc))
            elif Path(path).exists() and "cannot be read" in str(exc):
                raise ValueError(f"the base version of {exc}") from exc
            continue
        found += got
        if r:
            r.gaps += [f"{path}: {n}" for n in notes if "not checked" in n]
            r.notes += [f"{path}: {n}" for n in notes if "not checked" not in n]
    return lockfiles.merge(found)


def audit(a) -> tuple[Report, dict]:
    r = Report()
    top = git("rev-parse", "--show-toplevel").strip()
    os.chdir(top)
    files = sorted(set(git("ls-files", "-co", "--exclude-standard", "-z").split("\0")) - {""})
    files = [f for f in files if "node_modules/" not in f and Path(f).is_file()]
    mine, others = [f for f in files if lockfiles.READ.search(f)], [f for f in files if lockfiles.UNREAD.search(f)]
    base = ""
    if not a.all:
        base = base_ref(a.base)
        touched = set(git("diff", "--name-only", "-z", base).split("\0")) | set(git("ls-files", "-o", "--exclude-standard", "-z").split("\0"))
        mine, others = [f for f in mine if f in touched], [f for f in others if f in touched]
    r.gaps += [f"{f}: this kind of lockfile is not read, so its packages were not checked" for f in others]
    new = load(mine, None, r)
    old = load(mine, base, None) if base else {}
    versions: dict = {}
    for p in old.values():
        versions.setdefault((p.eco, p.name), []).append(p.version)
    if a.all:
        todo = list(new.values())
        for p in todo:
            entries(p, p.seen, r)
    else:
        todo = compare(new, old, r)
    for p in todo:
        if any(fnmatch(p.name, g) for g in a.private or []):
            p.public, p.why_not = False, "named with --private"
        if p.public and not p.version:
            p.public, p.why_not = False, "no version recorded"
    ask, hidden = [p for p in todo if p.public], [p for p in todo if not p.public]
    stats = {"mode": "every package" if a.all else f"changes since {base[:9]}", "lockfiles": mine, "packages": len(new), "looked_at": len(todo),
             "sent": 0 if a.offline else len(ask), "not_sent": [f"{p.name}@{p.version}: {p.why_not}" for p in hidden]}
    seen_before = {n for e, n in versions}
    known = {e: {n for ee, n in versions if ee == e} for e in ("npm", "PyPI")}
    twins = {p.key: looks_like(p, known[p.eco]) for p in todo if a.all is False and p.name not in seen_before}
    if a.offline:
        for p in todo:
            if twins.get(p.key):
                r.add("MEDIUM", p, f"its name is almost `{twins[p.key]}`", f"Check that `{twins[p.key]}` was not meant.")
        if ask:
            r.gaps.append("--offline: known vulnerabilities, age, install scripts and licences were not checked")
        return r, stats
    if ask:
        try:
            advisories(ask, r)
        except OSError as exc:
            r.gaps.append(f"known vulnerabilities were not checked: {exc}")
        close = sorted((p for p in ask if p.direct or not a.all), key=lambda p: (not p.direct, p.name))
        if len(close) > MAX_LOOKUPS:
            r.gaps.append(f"age, install scripts and licences: only {MAX_LOOKUPS} of {len(close)} packages were checked, direct ones first")
            close = close[:MAX_LOOKUPS]

        def look(p: Package):
            was = sorted(versions.get((p.eco, p.name), []), key=numbers)
            try:
                return p, was[-1] if was else "", facts(p, was[-1] if was else ""), None
            except (OSError, ValueError, KeyError) as exc:
                return p, "", None, exc
        with ThreadPoolExecutor(8) as pool:
            answers = list(pool.map(look, close))
        failed = [x for x in answers if x[3]]
        if failed:
            r.gaps.append(f"the registry gave no answer for {len(failed)} package(s), first {failed[0][0].name}: {failed[0][3]}")
        for p, was, f, exc in answers:
            if exc is None:
                judge(p, f, was, twins.get(p.key, ""), r)
    return r, stats


def show(r: Report, s: dict) -> str:
    out = [f"deps: {s['mode']} · {', '.join(s['lockfiles']) or 'no lockfile to read'} · {s['looked_at']} package(s) looked at, "
           f"{s['sent']} name(s) sent to OSV and the registries"]
    r.findings.sort(key=lambda f: (RANK[f["level"]], not f["direct"], f["package"]))
    for f in r.findings:
        kind = ("direct" if f["direct"] else "indirect") + (", dev only" if f["dev"] else "")
        out += [f"{f['level']:<6} {f['package']}@{f['version']} ({kind}; {f['files'][0]}): {f['what']}", f"       {f['do']}"]
    if s["not_sent"]:
        out.append(f"NOT SENT, so not checked online ({len(s['not_sent'])}): " + "; ".join(s["not_sent"][:12]) + (" ..." if len(s["not_sent"]) > 12 else ""))
    out += [f"NOT CHECKED {g}" for g in r.gaps] + [f"NOTE   {n}" for n in r.notes]
    n = {k: sum(f["level"] == k for f in r.findings) for k in RANK}
    out.append(f"deps: {n['HIGH']} high, {n['MEDIUM']} medium, {n['LOW']} low" + (f", {len(r.gaps)} part(s) not checked" if r.gaps else ""))
    return "\n".join(out)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--private", action="append")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.all and a.base:
        ap.error("--all and --base do not go together")
    try:
        r, stats = audit(a)
    except (ValueError, FileNotFoundError) as exc:
        print(f"deps: {exc}", file=sys.stderr)
        return 2
    text = show(r, stats)
    print(json.dumps({"findings": r.findings, "not_checked": r.gaps, "notes": r.notes, **stats}, indent=1) if a.json else text)
    return 1 if any(f["level"] == "HIGH" for f in r.findings) else 3 if r.gaps else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
