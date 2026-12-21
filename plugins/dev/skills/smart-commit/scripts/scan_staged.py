#!/usr/bin/env python3
"""Flag staged files that should not be committed, without printing what matched.

    python3 scan_staged.py [--repo DIR] [--max-mb N]

Checks every staged (added, copied, modified or renamed) file for:
  credential-name   a file name that usually holds secrets (dotenv files, private keys, ...)
  key-pattern       an added line that looks like a key or token
  large             a staged blob over --max-mb (default 1)
  binary            a binary file
  generated         a path inside a build, cache or dependency folder

Output: one tab-separated line per flag (path, line or -, kind); nothing when clean.
Matched text is never printed. Files flagged by name are not read at all.
Exit codes: 0 clean, 1 flagged, 2 not a git repo or git failed.
"""
import argparse
import fnmatch
import re
import subprocess
import sys

DOT = "."
CREDENTIAL_NAMES = [
    DOT + "env", DOT + "env.*", "*" + DOT + "env", DOT + "envrc",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
    "*.pem", "*.key", "*.p12", "*.pfx", "*.keystore", "*.jks", "credentials", "credentials.json",
    "service-account*.json", DOT + "npmrc", DOT + "pypirc", DOT + "netrc", DOT + "git-credentials",
    "*.tfvars", "secrets.*", "*.kdbx",
]
CREDENTIAL_DIRS = {"secrets", DOT + "ssh", DOT + "aws", DOT + "gnupg"}
ALLOWED_NAMES = [DOT + "env.example", DOT + "env.sample", DOT + "env.template", "*.pub"]
GENERATED_DIRS = {"node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next",
                  "target", ".pytest_cache", ".mypy_cache", "coverage", ".tox"}
GENERATED_NAMES = ["*.pyc", ".DS_Store", "Thumbs.db", "*.log"]
KEY_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"),
]


def git(repo, *args):
    out = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode(errors="replace").strip())
    return out.stdout


def match_any(name, patterns):
    return any(fnmatch.fnmatch(name, p) for p in patterns)


def name_flags(path):
    parts = path.split("/")
    name = parts[-1]
    flags = []
    if not match_any(name, ALLOWED_NAMES) and (
            match_any(name, CREDENTIAL_NAMES) or CREDENTIAL_DIRS & set(parts[:-1])):
        flags.append("credential-name")
    if GENERATED_DIRS & set(parts[:-1]) or match_any(name, GENERATED_NAMES):
        flags.append("generated")
    return flags


def added_lines(repo, path):
    """Yield (line number, text) for lines the staged diff adds to path."""
    diff = git(repo, "diff", "--cached", "-U0", "--no-color", "--no-ext-diff", "--", path)
    line = 0
    for raw in diff.decode("utf-8", errors="replace").splitlines():
        if raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            line = int(m.group(1)) if m else 0
        elif raw.startswith("+") and not raw.startswith("+++"):
            yield line, raw[1:]
            line += 1


def scan(repo, max_mb=1.0):
    flags = []
    paths = git(repo, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").decode().split("\0")
    binary = set()
    rows = git(repo, "diff", "--cached", "--numstat", "-z", "--diff-filter=ACMR").decode().split("\0")
    for row in rows:
        bits = row.split("\t")
        if len(bits) == 3 and bits[0] == "-":
            binary.add(bits[2])
    for path in filter(None, paths):
        by_name = name_flags(path)
        flags += [(path, "-", k) for k in by_name]
        size = int(git(repo, "cat-file", "-s", f":{path}").decode().strip() or 0)
        if size > max_mb * 1024 * 1024:
            flags.append((path, "-", "large"))
        if path in binary:
            flags.append((path, "-", "binary"))
            continue
        if "credential-name" in by_name:
            continue  # never read a likely credential file
        for n, text in added_lines(repo, path):
            if any(p.search(text) for p in KEY_PATTERNS):
                flags.append((path, str(n), "key-pattern"))
    return flags


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--max-mb", type=float, default=1.0)
    a = ap.parse_args(argv)
    try:
        flags = scan(a.repo, a.max_mb)
    except (RuntimeError, FileNotFoundError) as e:
        print(f"git failed: {e}", file=sys.stderr)
        return 2
    for path, line, kind in flags:
        print(f"{path}\t{line}\t{kind}")
    return 1 if flags else 0


if __name__ == "__main__":
    sys.exit(main())
