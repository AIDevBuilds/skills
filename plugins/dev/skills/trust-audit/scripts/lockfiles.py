"""Reads lockfiles into one shape: {(ecosystem, name, version): Package}. Installs and runs nothing.

Read: package-lock.json and npm-shrinkwrap.json, pnpm-lock.yaml, uv.lock, requirements*.txt (lines with
`==`). A package counts as public only when the lockfile shows that it comes from the public registry;
the names of all others are never sent anywhere.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

import yamlread

READ = re.compile(r"(?:^|/)(?:package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|uv\.lock|requirements[\w.-]*\.txt)$")
UNREAD = re.compile(r"(?:^|/)(?:yarn\.lock|bun\.lockb?|deno\.lock|poetry\.lock|pdm\.lock|Pipfile\.lock|pylock[\w.]*\.toml|Cargo\.lock|"
                    r"go\.sum|Gemfile\.lock|composer\.lock|Package\.resolved|pubspec\.lock|gradle\.lockfile|packages\.lock\.json)$")
NPM_HOSTS = {"registry.npmjs.org", "registry.yarnpkg.com"}
PYPI_HOSTS = {"pypi.org", "files.pythonhosted.org"}
# pnpm does not record the registry. A scope that is not well known may be a company's own.
PUBLIC_SCOPES = set("""@types @babel @eslint @typescript-eslint @jest @vitest @vitejs @rollup @esbuild @swc @next @nestjs @angular
@vue @nuxt @svelte @sveltejs @astrojs @remix-run @react-native @react-navigation @reduxjs @tanstack @radix-ui @mui @emotion
@storybook @testing-library @playwright @aws-sdk @smithy @azure @google-cloud @firebase @opentelemetry @sentry @prisma @trpc
@tailwindcss @floating-ui @headlessui @heroicons @fortawesome @octokit @npmcli @nodelib @jridgewell @humanwhocodes @isaacs
@img @parcel @webassemblyjs @xtuc @sindresorhus @szmarczak @tootallnate @pkgjs @ungap @popperjs @hapi @fastify @graphql-tools
@apollo @modelcontextprotocol @anthropic-ai @grpc @protobufjs @ampproject @istanbuljs @sinonjs @sinclair @standard-schema
@napi-rs @emnapi @tybalt @unrs @oxc-project @biomejs @cloudflare @vercel @supabase @stripe @shikijs @mdx-js @lit @lezer @codemirror""".split())


@dataclass
class Package:
    eco: str  # npm | PyPI
    name: str
    version: str
    files: list = field(default_factory=list)
    direct: bool = False
    dev: bool = False
    public: bool = False
    why_not: str = ""  # why it is not looked up
    source: str = ""  # the recorded download address
    integrity: str = ""
    seen: list = field(default_factory=list)  # every (address, checksum) recorded for it; nested copies have their own
    install_script: bool = False
    licence: str = ""

    @property
    def key(self):
        return self.eco, self.name, self.version


def _npm_source(p: Package, address: str) -> None:
    p.source = address
    u = urlsplit(address)
    if u.scheme in ("http", "https") and u.hostname in NPM_HOSTS:
        p.public = True
    elif not address:
        p.why_not = "the lockfile records no registry for it"
    elif u.scheme in ("http", "https"):
        p.why_not = f"comes from {u.hostname}"
    else:
        p.why_not = "a git link or local folder"


def npm(text: str) -> tuple[list[Package], list[str]]:
    data = json.loads(text)
    out: list[Package] = []
    if "packages" in data:
        root = data["packages"].get("", {})
        direct = {n for k in ("dependencies", "devDependencies", "optionalDependencies") for n in root.get(k) or {}}
        for path, e in data["packages"].items():
            if "node_modules/" not in path or e.get("link"):
                continue
            alias = path.rsplit("node_modules/", 1)[1]
            p = Package("npm", e.get("name") or alias, str(e.get("version") or ""))
            p.direct = path == "node_modules/" + alias and alias in direct
            p.dev = bool(e.get("dev"))
            p.integrity, p.install_script = e.get("integrity") or "", bool(e.get("hasInstallScript"))
            p.licence = e.get("license") if isinstance(e.get("license"), str) else ""
            if e.get("inBundle"):
                p.why_not = "shipped inside another package"
            else:
                _npm_source(p, e.get("resolved") or "")
            out.append(p)
        return out, []

    def walk(deps: dict, top: bool) -> None:
        for name, e in deps.items():
            p = Package("npm", name, str(e.get("version") or ""), direct=top, dev=bool(e.get("dev")),
                        integrity=e.get("integrity") or "")
            _npm_source(p, e.get("resolved") or "")
            out.append(p)
            walk(e.get("dependencies") or {}, False)
    walk(data.get("dependencies") or {}, True)
    return out, ["an old lockfile version: which packages are direct is a guess"] if out else []


def pnpm(text: str) -> tuple[list[Package], list[str]]:
    data = yamlread.parse(text)
    if not isinstance(data, dict):
        raise ValueError("not a pnpm lockfile")
    direct = set()
    importers = data.get("importers") or {".": data}
    for imp in importers.values():
        for k in ("dependencies", "devDependencies", "optionalDependencies"):
            for name, e in ((imp.get(k) if isinstance(imp, dict) else None) or {}).items():
                v = e.get("version", "") if isinstance(e, dict) else e
                direct.add((str(name), str(v).split("(")[0]))
    out = []
    for key, e in (data.get("packages") or {}).items():
        e = e if isinstance(e, dict) else {}
        spec = str(key).lstrip("/").split("(")[0]
        m = re.match(r"(@[^/]+/[^@/]+|[^@/]+)[@/](.+)$", spec)
        if not m:
            continue
        name, version = m[1], re.sub(r"_.*$", "", m[2]) if re.match(r"\d", m[2]) else m[2]
        res = e.get("resolution") if isinstance(e.get("resolution"), dict) else {}
        p = Package("npm", name, str(e.get("version") or version), integrity=str(res.get("integrity") or ""))
        p.direct = (name, version) in direct
        p.dev = e.get("dev") == "true"
        p.install_script = e.get("requiresBuild") == "true"
        if res.get("tarball") or res.get("repo") or res.get("type") or not re.match(r"\d", version):
            _npm_source(p, str(res.get("tarball") or res.get("repo") or version))
        elif name.startswith("@") and name.split("/")[0] not in PUBLIC_SCOPES:
            p.why_not = f"pnpm does not record the registry, and {name.split('/')[0]} may be private"
        else:
            p.public = True
        out.append(p)
    return out, []


def uv(text: str) -> tuple[list[Package], list[str]]:
    out, direct = [], set()
    for block in re.split(r"(?m)^\[\[package\]\]\s*$", text)[1:]:
        head = re.split(r"(?m)^\[(?!\[)", block)[0]
        name = re.search(r'(?m)^name = "([^"]+)"', head)
        version = re.search(r'(?m)^version = "([^"]+)"', head)
        src = re.search(r"(?m)^source = \{ *(\w+) = \"([^\"]*)\"", head)
        if not name:
            continue
        kind, where = (src[1], src[2]) if src else ("", "")
        if kind in ("editable", "virtual", "directory"):  # the project itself
            direct |= set(re.findall(r'\{ name = "([^"]+)"', block))
            continue
        p = Package("PyPI", name[1].lower(), version[1] if version else "", source=where)
        got = re.search(r'hash = "([^"]+)"', block)
        p.integrity = got[1] if got else ""
        if kind == "registry" and urlsplit(where).hostname in PYPI_HOSTS:
            p.public = True
        else:
            p.why_not = f"comes from {urlsplit(where).hostname or kind or 'an unknown place'}" if kind == "registry" else "a git link, address or local folder"
        out.append(p)
    for p in out:
        p.direct = p.name in direct
    return out, []


def requirements(text: str) -> tuple[list[Package], list[str]]:
    out, notes, loose = [], [], []
    text = re.sub(r"\\\n", " ", text)
    other = re.search(r"(?m)^\s*(?:-i|--index-url|--extra-index-url|--find-links|-f)[ =]+(\S+)", text)
    private = bool(other and urlsplit(other[1]).hostname not in PYPI_HOSTS)
    for line in text.splitlines():
        line = re.sub(r"(?:^|\s)#.*", "", line).strip()
        if not line or line.startswith("-") and not line.startswith("-e"):
            continue
        m = re.match(r"([A-Za-z0-9][\w.-]*)\s*(?:\[[^\]]*\])?\s*===?\s*([\w.!+-]+)(?![\w.*])", line)
        if not m:
            loose.append(re.split(r"[\s;<>=~!@\[]", line, maxsplit=1)[0] or line[:40])
            continue
        p = Package("PyPI", re.sub(r"[-_.]+", "-", m[1]).lower(), m[2], direct=True, public=not private)
        p.integrity = " ".join(sorted(re.findall(r"--hash=(\S+)", line)))
        p.why_not = "the file names another package index" if private else ""
        out.append(p)
    if loose:
        notes.append(f"{len(loose)} line(s) without an exact version, not checked: {', '.join(loose[:6])}")
    return out, notes


def read(path: str, text: str) -> tuple[list[Package], list[str]]:
    """The packages of one lockfile and notes on what was not read. Raises ValueError when unreadable."""
    base = unquote(path.rsplit("/", 1)[-1])
    try:
        got, notes = (npm if base.endswith(".json") else pnpm if base == "pnpm-lock.yaml" else uv if base == "uv.lock"
                      else requirements)(text)
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError(f"{path}: cannot be read ({exc})") from exc
    for p in got:
        p.files = [path]
    return got, notes


def merge(packages: list[Package]) -> dict:
    out: dict = {}
    for p in packages:
        old = out.get(p.key)
        pair = (p.source, p.integrity)
        if old is None:
            p.seen = [pair]
            out[p.key] = p
            continue
        old.files = sorted(set(old.files + p.files))
        old.seen += [pair] if pair not in old.seen else []
        old.direct |= p.direct
        old.dev &= p.dev
        old.install_script |= p.install_script
        if not p.public and not old.why_not:  # private anywhere: do not send the name
            old.public, old.why_not = False, p.why_not
    return out
