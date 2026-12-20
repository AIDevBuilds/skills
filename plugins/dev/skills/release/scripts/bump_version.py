#!/usr/bin/env python3
"""Find, check and change the version fields a release touches. Dry run unless --write.

    bump_version.py detect [--root DIR] [--plugin NAME]
    bump_version.py bump (major|minor|patch|X.Y.Z) [--root DIR] [--plugin NAME] [--write]

Without --plugin it reads the repo's own version fields, whichever exist:
  .claude-plugin/plugin.json, package.json, pyproject.toml ([project] version), VERSION
With --plugin NAME (a marketplace repo) it reads that plugin's fields:
  plugins/NAME/.claude-plugin/plugin.json, its entry in .claude-plugin/marketplace.json,
  and plugins/NAME/package.json if present

`bump` refuses when the fields disagree, prints a diff of every change, and writes only with
--write. Edits replace the version text in place, so the rest of each file keeps its layout.
Exit codes: 0 ok, 1 refused (disagreement, nothing found, unsupported), 2 bad usage.
Standard library only.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?$")
JSON_VERSION = re.compile(r'("version"\s*:\s*")([^"]*)(")')


@dataclass
class Field:
    path: Path
    label: str
    version: str
    span: tuple[int, int]  # where the version text sits in the file


class Refused(Exception):
    pass


def json_top_version(path: Path, label: str) -> Field | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    if "version" not in data:
        return None
    # the top-level key is the first "version" at one level of indentation or less
    for m in JSON_VERSION.finditer(text):
        depth = text.count("{", 0, m.start()) - text.count("}", 0, m.start())
        if depth == 1:
            if m.group(2) != data["version"]:
                raise Refused(f"{path}: could not locate the version text safely")
            return Field(path, label, m.group(2), m.span(2))
    raise Refused(f"{path}: could not locate the version text safely")


def marketplace_entry(path: Path, name: str) -> Field | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    entry = next((p for p in data.get("plugins", []) if p.get("name") == name), None)
    if not entry or "version" not in entry:
        return None
    start = re.search(r'"name"\s*:\s*"' + re.escape(name) + '"', text)
    if not start:
        raise Refused(f"{path}: plugin {name} not found as text")
    nxt = re.search(r'"name"\s*:\s*"', text[start.end():])
    end = start.end() + nxt.start() if nxt else len(text)
    m = JSON_VERSION.search(text, start.end(), end)
    if not m or m.group(2) != entry["version"]:
        raise Refused(f"{path}: could not locate the version of {name} safely")
    return Field(path, f"marketplace entry '{name}'", m.group(2), m.span(2))


def pyproject(path: Path) -> Field | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    sec = re.search(r"^\[project\]\s*$", text, re.M)
    if not sec:
        return None
    nxt = re.search(r"^\[", text[sec.end():], re.M)
    end = sec.end() + nxt.start() if nxt else len(text)
    body = text[sec.end():end]
    if re.search(r'^dynamic\s*=.*"version"', body, re.M):
        raise Refused(f"{path}: version is dynamic (set by a build tool); bump it there")
    m = re.compile(r'^version\s*=\s*"([^"]+)"', re.M).search(text, sec.end(), end)
    return Field(path, "pyproject [project] version", m.group(1), m.span(1)) if m else None


def version_file(path: Path) -> Field | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    v = text.strip()
    if not SEMVER.match(v):
        return None
    start = text.index(v)
    return Field(path, "VERSION file", v, (start, start + len(v)))


def detect(root: Path, plugin: str | None) -> list[Field]:
    if plugin:
        base = root / "plugins" / plugin
        if not base.is_dir():
            raise Refused(f"no plugin folder plugins/{plugin}")
        found = [json_top_version(base / ".claude-plugin" / "plugin.json", "plugin.json"),
                 marketplace_entry(root / ".claude-plugin" / "marketplace.json", plugin),
                 json_top_version(base / "package.json", "package.json")]
    else:
        found = [json_top_version(root / ".claude-plugin" / "plugin.json", "plugin.json"),
                 json_top_version(root / "package.json", "package.json"),
                 pyproject(root / "pyproject.toml"),
                 version_file(root / "VERSION")]
    return [f for f in found if f]


def next_version(current: str, how: str) -> str:
    if SEMVER.match(how):
        return how
    m = SEMVER.match(current)
    if not m:
        raise Refused(f"current version '{current}' is not MAJOR.MINOR.PATCH")
    major, minor, patch = map(int, m.groups())
    if how == "major":
        return f"{major + 1}.0.0"
    if how == "minor":
        return f"{major}.{minor + 1}.0"
    if how == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise Refused(f"bump must be major, minor, patch or X.Y.Z, not '{how}'")


def plan(root: Path, plugin: str | None, how: str) -> tuple[str, str, dict[Path, str]]:
    fields = detect(root, plugin)
    if not fields:
        raise Refused("no version field found" + (f" for plugin {plugin}" if plugin else ""))
    versions = {f.version for f in fields}
    if len(versions) > 1:
        raise Refused("version fields disagree: " + ", ".join(f"{f.path.relative_to(root)} ({f.label}) = {f.version}" for f in fields))
    current = fields[0].version
    new = next_version(current, how)
    parts = [int(x) for x in SEMVER.match(new).groups()]
    if parts <= [int(x) for x in SEMVER.match(current).groups()]:
        raise Refused(f"new version {new} is not above {current}")
    out: dict[Path, str] = {}
    for f in sorted(fields, key=lambda f: -f.span[0]):  # later spans first, same file safe
        text = out.get(f.path, f.path.read_text(encoding="utf-8"))
        out[f.path] = text[:f.span[0]] + new + text[f.span[1]:]
    return current, new, out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Detect and bump version fields.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("detect", "bump"):
        p = sub.add_parser(name)
        if name == "bump":
            p.add_argument("how")
            p.add_argument("--write", action="store_true")
        p.add_argument("--root", type=Path, default=Path.cwd())
        p.add_argument("--plugin")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.cmd == "detect":
            fields = detect(root, args.plugin)
            for f in fields:
                print(f"{f.path.relative_to(root)}\t{f.label}\t{f.version}")
            if not fields:
                raise Refused("no version field found")
            if len({f.version for f in fields}) > 1:
                raise Refused("version fields disagree")
            return 0
        current, new, changes = plan(root, args.plugin, args.how)
        for path, text in changes.items():
            old = path.read_text(encoding="utf-8")
            rel = str(path.relative_to(root))
            sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), text.splitlines(True), rel, rel))
        if args.write:
            for path, text in changes.items():
                path.write_text(text, encoding="utf-8")
            for f in detect(root, args.plugin):
                if f.version != new:
                    raise Refused(f"{f.path}: reads {f.version} after writing, expected {new}")
            print(f"written: {current} -> {new} in {len(changes)} file(s)")
        else:
            print(f"dry run: {current} -> {new} in {len(changes)} file(s); add --write to apply")
        return 0
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
