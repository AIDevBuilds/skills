"""Tests for trust-audit's scripts. No network: the lookups are answered from the tables below.
Run: python3 test_trust_audit.py"""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import deps  # noqa: E402
import lockfiles  # noqa: E402
import workflows  # noqa: E402
import yamlread  # noqa: E402

PUBLIC = "https://registry.npmjs.org/"


def entry(name, version, **kw):
    return {"version": version, "resolved": f"{PUBLIC}{name}/-/{name.split('/')[-1]}-{version}.tgz", "integrity": f"sha512-{name}{version}", **kw}


def npm_lock(direct=(), **packages):
    """packages: name -> entry"""
    return json.dumps({"lockfileVersion": 3, "packages": {"": {"dependencies": {n: "*" for n in direct}},
                                                         **{"node_modules/" + n: e for n, e in packages.items()}}})


def stamp(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def npm_doc(versions, first=900.0, licence="MIT", scripts=None, licences=None, deprecated=None):
    """versions: {version: age in days}"""
    return {"time": {"created": stamp(first), **{v: stamp(d) for v, d in versions.items()}},
            "versions": {v: {"license": (licences or {}).get(v, licence), "scripts": (scripts or {}).get(v, {}),
                             **({"deprecated": deprecated} if deprecated else {})} for v in versions}}


class Repo(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        self.root = Path(t.name).resolve()
        os.chdir(self.root)
        self.git("init", "-q", "-b", "main")
        self.asked, self.docs, self.vulns, self.down = [], {}, {}, False
        real = deps.fetch
        self.addCleanup(setattr, deps, "fetch", real)
        deps.fetch = self.fetch

    def git(self, *a):
        p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    def put(self, path, text):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def base(self, path, text):
        self.put(path, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "work")

    def fetch(self, url, body=None):
        self.asked.append((url, body))
        if self.down:
            raise OSError("api.osv.dev: no route")
        if url.endswith("querybatch"):
            return {"results": [{"vulns": [{"id": i} for i, v in self.vulns.items() if v[:2] == (q["package"]["name"], q["version"])]} for q in body["queries"]]}
        if "/vulns/" in url:
            name, _, fixed, level = self.vulns[url.rsplit("/", 1)[1]]
            return {"id": "x", "summary": "it leaks", "database_specific": {"severity": level},
                    "affected": [{"package": {"name": name}, "ranges": [{"type": "SEMVER", "events": [{"introduced": "0"}] + ([{"fixed": fixed}] if fixed else [])}]}]}
        return self.docs.get(url.replace(PUBLIC, "").replace("%2F", "/"))

    def run_tool(self, tool, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = tool.main(list(args))
        return code, out.getvalue()

    def sent(self):
        return json.dumps(self.asked)


class Deps(Repo):
    def change(self, new, **docs):
        self.base("package-lock.json", npm_lock(["left"], left=entry("left", "1.0.0")))
        self.docs = {"left": npm_doc({"1.0.0": 500, "1.0.1": 400, "2.0.0": 300}), **{k.replace("__", "/"): v for k, v in docs.items()}}
        self.put("package-lock.json", new)

    def test_new_lookalike_with_install_script(self):
        self.change(npm_lock(["left", "expresss"], left=entry("left", "1.0.0"), expresss=entry("expresss", "1.0.0", hasInstallScript=True)),
                    expresss=npm_doc({"1.0.0": 3}, first=3, scripts={"1.0.0": {"postinstall": "node x.js"}}))
        code, out = self.run_tool(deps, "--base", "main")
        self.assertEqual(code, 1, out)
        for text in ("HIGH   expresss@1.0.0 (direct", "almost `express`", "3 days ago", "node x.js"):
            self.assertIn(text, out)
        self.assertNotIn('"left"', self.sent())  # not changed, not asked about

    def test_vulnerability_with_a_patch_fix(self):
        self.change(npm_lock(["left"], left=entry("left", "1.0.1")))
        self.vulns = {"GHSA-1": ("left", "1.0.1", "1.0.4", "HIGH")}
        code, out = self.run_tool(deps, "--base", "main")
        self.assertEqual(code, 1, out)
        self.assertIn("GHSA-1 it leaks", out)
        self.assertIn("Go to 1.0.4 (patch).", out)

    def test_a_withdrawn_fix_is_not_recommended(self):
        doc = npm_doc({"1.0.1": 400, "1.0.4": 90, "1.0.5": 80, "1.1.0-beta": 70, "2.0.0": 60})
        doc["versions"]["1.0.4"]["deprecated"] = "Bad release"
        self.change(npm_lock(["left"], left=entry("left", "1.0.1")))
        self.docs["left"] = doc
        self.vulns = {"GHSA-1": ("left", "1.0.1", "1.0.4", "HIGH")}
        self.assertIn("Go to 1.0.5 (patch).", self.run_tool(deps, "--base", "main")[1])
        doc["versions"]["1.0.5"]["deprecated"] = "Bad too"
        self.assertIn("Go to 1.0.4 (patch).", self.run_tool(deps, "--base", "main")[1])  # nothing better in 1.x

    def test_malware(self):
        self.change(npm_lock(["left"], left=entry("left", "1.0.1")))
        self.vulns = {"MAL-9": ("left", "1.0.1", "", "")}
        self.assertIn("listed as MALWARE (MAL-9)", self.run_tool(deps, "--base", "main")[1])

    def test_no_network_is_never_clean(self):
        self.change(npm_lock(["left"], left=entry("left", "1.0.1")))
        self.down = True
        code, out = self.run_tool(deps, "--base", "main")
        self.assertEqual(code, 3, out)
        self.assertIn("NOT CHECKED known vulnerabilities were not checked", out)

    def test_private_names_are_never_sent(self):
        acme = {"version": "1.0.0", "resolved": "https://npm.acme.example/@acme/pay/-/pay-1.0.0.tgz", "integrity": "sha512-a"}
        gitdep = {"version": "1.0.0", "resolved": "git+ssh://git@github.com/acme/secret-tool.git#" + "a" * 40}
        blank = {"version": "1.0.0"}
        self.change(npm_lock([], left=entry("left", "1.0.0"), **{"@acme/pay": acme, "secret-tool": gitdep, "no-source": blank, "ours": entry("ours", "1.0.0")}))
        code, out = self.run_tool(deps, "--base", "main", "--private", "ours")
        self.assertEqual(code, 0, out)
        for name in ("acme", "secret-tool", "no-source", "ours"):
            self.assertNotIn(name, self.sent())
        self.assertIn("NOT SENT, so not checked online (4)", out)
        self.assertIn("@acme/pay@1.0.0: comes from npm.acme.example", out)

    def test_same_version_other_contents(self):
        self.change(npm_lock(["left"], left={**entry("left", "1.0.0"), "integrity": "sha512-other"}))
        code, out = self.run_tool(deps, "--base", "main", "--offline")
        self.assertEqual(code, 1, out)
        self.assertIn("the checksum changed", out)

    def test_another_package_under_this_name(self):
        self.change(npm_lock(["left"], left={**entry("left", "1.0.1"), "resolved": PUBLIC + "evil/-/evil-1.0.1.tgz"}))
        self.assertIn("downloads another package under this name: evil", self.run_tool(deps, "--base", "main", "--offline")[1])

    def test_an_address_changed_on_the_same_host(self):
        self.change(npm_lock(["left"], left=entry("left", "1.0.0")))
        for path, said in (("evil/-/evil-1.0.0.tgz", "another package under this name: evil"), ("left/-/left-0.9.0.tgz", "another version than it names: left-0.9.0.tgz")):
            self.put("package-lock.json", npm_lock(["left"], left={**entry("left", "1.0.0"), "resolved": PUBLIC + path}))
            code, out = self.run_tool(deps, "--base", "main", "--offline")
            self.assertEqual((code, said in out), (1, True), out)

    def test_a_swap_in_a_nested_copy(self):
        two = {"left": entry("left", "1.0.0"), "b/node_modules/left": entry("left", "1.0.0")}
        self.base("package-lock.json", npm_lock(["left"], **two))
        two["b/node_modules/left"]["integrity"] = "sha512-other"
        self.put("package-lock.json", npm_lock(["left"], **two))
        self.assertIn("the checksum changed", self.run_tool(deps, "--base", "main", "--offline")[1])
        self.assertIn("different contents for the same version", self.run_tool(deps, "--all", "--offline")[1])

    def test_plain_http(self):
        self.change(npm_lock(["left"], left={**entry("left", "1.0.1"), "resolved": "http://registry.npmjs.org/left/-/left-1.0.1.tgz"}))
        self.assertIn("downloaded over http", self.run_tool(deps, "--base", "main", "--offline")[1])

    def test_an_alias_is_not_a_swap(self):
        self.change(npm_lock(["left"], left=entry("left", "1.0.0"), short={**entry("long-name", "1.0.0"), "name": "long-name"}), **{"long-name": npm_doc({"1.0.0": 200})})
        self.assertEqual(self.run_tool(deps, "--base", "main")[0], 0)

    def test_new_install_script_licence_and_missing_version(self):
        self.change(npm_lock(["left"], left=entry("left", "2.0.0")),
                    left=npm_doc({"1.0.0": 500, "2.0.0": 100}, scripts={"2.0.0": {"install": "make"}}, licences={"2.0.0": "AGPL-3.0"}))
        code, out = self.run_tool(deps, "--base", "main")
        self.assertIn("this version is the first one that runs a script", out)
        self.assertIn("MEDIUM left@2.0.0 (direct; package-lock.json): the licence changed from MIT to AGPL-3.0", out)
        self.docs["left"]["versions"].pop("2.0.0")
        self.assertIn("no longer on the registry", self.run_tool(deps, "--base", "main")[1])

    def test_a_quiet_update(self):
        self.change(npm_lock(["left"], left=entry("left", "1.0.1")))
        code, out = self.run_tool(deps, "--base", "main")
        self.assertEqual((code, "0 high, 0 medium, 0 low" in out), (0, True), out)

    def test_lockfile_of_another_kind(self):
        self.base("a.txt", "x")
        self.put("yarn.lock", "x")
        code, out = self.run_tool(deps, "--base", "main")
        self.assertEqual(code, 3, out)
        self.assertIn("yarn.lock: this kind of lockfile is not read", out)

    def test_broken_lockfile(self):
        self.base("package-lock.json", npm_lock())
        self.put("package-lock.json", "<<<<<<< HEAD")
        self.assertEqual(self.run_tool(deps, "--base", "main")[0], 3)

    def test_nothing_changed(self):
        self.base("package-lock.json", npm_lock(["left"], left=entry("left", "1.0.0")))
        code, out = self.run_tool(deps, "--base", "main")
        self.assertEqual((code, self.asked), (0, []), out)


class Lockfiles(unittest.TestCase):
    def names(self, path, text):
        got, notes = lockfiles.read(path, text)
        return {(p.name, p.version): p for p in got}, notes

    def test_pnpm(self):
        got, _ = self.names("pnpm-lock.yaml", """lockfileVersion: '9.0'
importers:
  .:
    dependencies:
      react:
        specifier: ^18
        version: 18.2.0
    devDependencies:
      '@acme/ui':
        specifier: 1.0.0
        version: 1.0.0(react@18.2.0)
packages:
  '@acme/ui@1.0.0':
    resolution: {integrity: sha512-a}
  '@types/node@20.1.0':
    resolution: {integrity: sha512-b}
  react@18.2.0:
    resolution: {integrity: sha512-c}
    engines: {node: '>=0.10.0'}
  tool@https://codeload.github.com/x/tool/tar.gz/abc:
    resolution: {tarball: https://codeload.github.com/x/tool/tar.gz/abc}
    version: 2.0.0
snapshots:
  react@18.2.0:
    dependencies:
      loose-envify: 1.4.0
""")
        self.assertEqual({k: (p.public, p.direct) for k, p in got.items()},
                         {("@acme/ui", "1.0.0"): (False, True), ("@types/node", "20.1.0"): (True, False), ("react", "18.2.0"): (True, True), ("tool", "2.0.0"): (False, False)})

    def test_pnpm_older_keys(self):
        got, _ = self.names("pnpm-lock.yaml", "lockfileVersion: '6.0'\npackages:\n  /@babel/core@7.1.0(x@1.0.0):\n    resolution: {integrity: sha512-a}\n    requiresBuild: true\n  /ms/2.1.2:\n    resolution: {integrity: sha512-b}\n    dev: true\n")
        self.assertEqual(set(got), {("@babel/core", "7.1.0"), ("ms", "2.1.2")})
        self.assertTrue(got["@babel/core", "7.1.0"].install_script)

    def test_uv(self):
        got, _ = self.names("uv.lock", """version = 1
[[package]]
name = "app"
version = "0.1.0"
source = { virtual = "." }
dependencies = [
    { name = "httpx" },
]
[[package]]
name = "httpx"
version = "0.27.0"
source = { registry = "https://pypi.org/simple" }
sdist = { url = "https://files.pythonhosted.org/x.tar.gz", hash = "sha256:aa", size = 1 }
[[package]]
name = "inner"
version = "1.0"
source = { registry = "https://pypi.acme.example/simple" }
""")
        self.assertEqual({k[0]: (p.public, p.direct) for k, p in got.items()}, {"httpx": (True, True), "inner": (False, False)})

    def test_requirements(self):
        got, notes = self.names("requirements.txt", "Flask_Login==0.6.3  # x\nhttpx[http2]==0.27.0 ; python_version > '3.8'\nyt-dlp>=2024\n-r other.txt\n-e .\ngit+https://x/y\n")
        self.assertEqual(set(got), {("flask-login", "0.6.3"), ("httpx", "0.27.0")})
        self.assertIn("without an exact version, not checked: yt-dlp", notes[0])
        got, _ = self.names("requirements.txt", "--extra-index-url https://pypi.acme.example/simple\nhttpx==0.27.0\n")
        self.assertFalse(got["httpx", "0.27.0"].public)

    def test_old_npm(self):
        got, _ = self.names("package-lock.json", json.dumps({"lockfileVersion": 1, "dependencies": {"a": {**entry("a", "1.0.0"), "dependencies": {"b": entry("b", "2.0.0")}}}}))
        self.assertEqual({k[0]: p.direct for k, p in got.items()}, {"a": True, "b": False})


class Yaml(unittest.TestCase):
    def test_shapes(self):
        self.assertEqual(yamlread.parse("a: 1 # c\nb:\n- x\n- k: v\n  l: [1, 'two, 2', {m: n}]\nc: |\n  one\n    two\n\n  three\nd: \"q # r\"\ne: {}\n'f g': https://x/y#z\nh: long\n  text\n"),
                         {"a": "1", "b": ["x", {"k": "v", "l": ["1", "two, 2", {"m": "n"}]}], "c": "one\n  two\n\nthree", "d": "q # r", "e": {}, "f g": "https://x/y#z", "h": "long text"})

    def test_unreadable_is_said(self):
        for text in ("a: !tag x\n", "a:\n\tb: c\n", "a: [1, 2\n", "a: *gone\n", "a: 1\n   b: 2\n", "just text\nmore: x\n"):
            with self.subTest(text=text), self.assertRaises(yamlread.Unreadable):
                yamlread.parse(text)


JOB = "permissions: {{contents: read}}\non: {on}\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n{steps}"


class Workflows(Repo):
    def scan(self, text, *args, name="x.yml"):
        self.put(".github/workflows/" + name, text)
        return self.run_tool(workflows, *(args or ("--all",)))

    def test_injection(self):
        run = "      - run: |\n          echo hi\n          echo \"${{ github.event.issue.title }}\"\n"
        code, out = self.scan(JOB.format(on="issues", steps=run))
        self.assertEqual(code, 1, out)
        self.assertIn("HIGH   .github/workflows/x.yml:9 puts `github.event.issue.title` into the script itself on `issues`", out)
        self.assertIn('use "$TITLE" in the script', out)
        code, out = self.scan(JOB.format(on="pull_request", steps=run.replace("issue.title", "pull_request.title")))
        self.assertEqual((code, "MEDIUM" in out), (0, True), out)

    def test_injection_through_env_and_github_script(self):
        steps = "      - run: echo ${{ env.T }}\n        env:\n          T: ${{ github.event.comment.body }}\n      - uses: actions/github-script@v8\n        with:\n          script: |\n            log(`${{ github.event.issue.body }}`)\n"
        out = self.scan(JOB.format(on="[issue_comment]", steps=steps))[1]
        self.assertEqual(out.count("HIGH"), 2, out)

    def test_safe_forms(self):
        steps = """      - if: contains(github.event.pull_request.title, 'x')
        run: echo "$T" ${{ github.event.pull_request.number }} ${{ github.sha }} ${{ contains(github.event.issue.body, 'y') }}
        env:
          T: ${{ github.event.pull_request.title }}
      - uses: actions/checkout@v7
"""
        code, out = self.scan(JOB.format(on="pull_request_target", steps=steps))
        self.assertEqual((code, "0 high, 0 medium, 0 basic" in out), (0, True), out)

    def test_fork_code_with_secrets(self):
        steps = "      - uses: actions/checkout@v4.3.1\n        with:\n          ref: ${{ github.event.pull_request.head.sha }}\n      - run: npm install\n"
        code, out = self.scan(JOB.format(on="pull_request_target", steps=steps))
        self.assertEqual(code, 1, out)
        self.assertIn("then line 10 runs with it", out)
        self.assertEqual(self.scan(JOB.format(on="pull_request", steps=steps))[0], 0)
        gated = JOB.format(on="pull_request_target", steps=steps).replace("    runs-on", "    if: github.event.pull_request.head.repo.full_name == github.repository\n    runs-on")
        code, out = self.scan(gated)
        self.assertEqual((code, "MEDIUM" in out), (0, True), out)
        self.assertIn("no later step was seen running it", self.scan(JOB.format(on="pull_request_target", steps=steps.split("      - run")[0]))[1])

    def test_the_steps_after_fork_code_are_still_read(self):
        steps = ("      - uses: actions/checkout@v4.3.1\n        with:\n          ref: ${{ github.event.pull_request.head.sha }}\n      - run: npm install\n"
                 "      - run: npm test\n      - run: echo ${{ github.event.pull_request.title }}\n")
        out = self.scan(JOB.format(on="pull_request_target", steps=steps))[1]
        self.assertIn("puts `github.event.pull_request.title` into the script", out)
        self.assertEqual(out.count("runs with it"), 1, out)

    def test_checkout_that_refuses_forks(self):
        steps = "      - uses: actions/checkout@{}\n        with:\n          ref: ${{{{ github.event.pull_request.head.sha }}}}\n{}      - run: npm install\n"
        sha = "a" * 40
        for on, ref, more, code in (
                ("pull_request_target", "v4", "", 0), ("pull_request_target", "v7.0.1", "", 0), ("pull_request_target", "v4.4.0", "", 0),
                ("pull_request_target", sha + " # v6.1.0", "", 0), ("workflow_run", "v5", "", 0),
                ("pull_request_target", "v4.3.1", "", 1), ("pull_request_target", "v1", "", 1), ("pull_request_target", sha, "", 1),
                ("pull_request_target", sha + " # v6.0.2", "", 1), ("[pull_request_target, issue_comment]", "v7", "", 1),
                ("pull_request_target", "v7", "          allow-unsafe-pr-checkout: true\n", 1)):
            with self.subTest(on=on, ref=ref, more=more):
                got, out = self.scan(JOB.format(on=on, steps=steps.format(ref, more)))
                self.assertEqual((got, "refuses a fork's code" in out), (code, not code), out)

    def test_comment_command_without_a_check(self):
        text = JOB.format(on="issue_comment", steps="      - run: ./deploy.sh\n        env: {K: '${{ secrets.K }}'}\n")
        self.assertIn("nothing checks who wrote it", self.scan(text)[1])
        self.assertNotIn("nothing checks", self.scan(text.replace("    runs-on", "    if: github.event.comment.author_association == 'OWNER'\n    runs-on"))[1])

    def test_pins(self):
        steps = "      - uses: some/tool@main\n      - uses: some/tool@v2\n      - uses: some/tool@" + "a" * 40 + "\n      - uses: ./local\n"
        text = JOB.format(on="push", steps=steps + "      - run: x\n        env: {K: '${{ secrets.K }}'}\n")
        out = self.scan(text)[1]
        self.assertIn("MEDIUM .github/workflows/x.yml:7 `some/tool@main`", out)
        self.assertIn("BASIC  .github/workflows/x.yml:8 `some/tool@v2`", out)
        self.assertIn("0 high, 1 medium, 1 basic", out)
        self.put(".github/workflows/actions.lock", "version: v0.0.3\n")
        self.assertIn("0 high, 0 medium, 0 basic", self.scan(text)[1])

    def test_permissions_agent_and_self_hosted(self):
        steps = "      - uses: anthropics/claude-code-action@" + "a" * 40 + "\n        with:\n          allowed_non_write_users: \"*\"\n          prompt: ${{ github.event.issue.body }}\n"
        text = JOB.format(on="[issues, pull_request]", steps=steps).replace("permissions: {contents: read}\n", "").replace("ubuntu-latest", "[self-hosted]")
        out = self.scan(text)[1]
        for part in ("no `permissions:` for job a", "lets anyone talk to the AI agent", "text from outside goes into the AI agent's `prompt`", "your own machine"):
            self.assertIn(part, out)

    def test_only_changed_files_and_unreadable_ones(self):
        self.base(".github/workflows/old.yml", JOB.format(on="issues", steps="      - run: echo ${{ github.event.issue.title }}\n"))
        code, out = self.scan(JOB.format(on="push", steps="      - run: make\n"), "--base", "main")
        self.assertEqual((code, "1 file(s) read" in out), (0, True), out)
        code, out = self.scan("on: push\njobs: !x\n", "--base", "main", name="y.yml")
        self.assertEqual((code, "NOT CHECKED .github/workflows/y.yml" in out), (3, True), out)


if __name__ == "__main__":
    unittest.main()
