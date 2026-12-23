#!/usr/bin/env python3
"""Checks GitHub Actions workflows for ways an outsider could run code or reach a secret. Reads files only.

  workflows.py [--base REF]   workflow files this branch or working tree changes (default base: main or master)
  workflows.py --all          every file in .github/workflows, and every action.yml
     --json                   the findings as JSON

HIGH: someone without write access can reach it, as far as the file shows. MEDIUM: one link must be checked by
hand. BASIC: good housekeeping, no attack by itself. The outsider is a person who opens a pull request from a
fork, an issue or a comment. What needs write access to the repository is not reported.

Exit code: 0 no HIGH finding, 1 at least one HIGH, 2 wrong usage, 3 a file could not be read. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deps import base_ref, git  # noqa: E402
from yamlread import Text, Unreadable, parse  # noqa: E402

RANK = {"HIGH": 0, "MEDIUM": 1, "BASIC": 2}
FILES = re.compile(r"^\.github/workflows/[^/]+\.ya?ml$|(?:^|/)action\.ya?ml$")
EXPR = re.compile(r"\$\{\{(.*?)\}\}", re.S)
# Fields an outsider fills in. Numbers, ids, SHAs and logins cannot carry a command.
OUTSIDE = re.compile(
    r"github\.head_ref\b|github\.event\.(?:issue|pull_request|discussion)\.(?:title|body)\b|"
    r"github\.event\.(?:comment|review|review_comment)\.body\b|"
    r"github\.event\.(?:pull_request|workflow_run)\.(?:head\.(?:ref|label|repo\.default_branch|repo\.description|repo\.homepage)|head_branch|display_title)\b|"
    r"github\.event\.workflow_run\.(?:head_commit\.(?:message|author\.(?:email|name))|pull_requests\S*\.head\.ref)\b|"
    r"github\.event\.(?:head_commit|commits\S*)\.(?:message|author\.(?:email|name))\b|github\.event\.pages\S*\.page_name\b")
# These run with the repository's own secrets and token, and an outsider can start them.
STRONG = {"pull_request_target", "issues", "issue_comment", "discussion", "discussion_comment", "workflow_run", "fork", "watch"}
WEAK = {"pull_request", "pull_request_review", "pull_request_review_comment"}  # from a fork: read-only token, no secrets
PR_HEAD = re.compile(r"github\.event\.pull_request\.head\.|github\.head_ref|github\.event\.workflow_run\.head_|refs/pull/|"
                     r"github\.event\.(?:issue|pull_request)\.number|github\.event\.number")
FETCHES_PR = re.compile(r"\bgh\s+pr\s+checkout\b|\bgit\s+(?:fetch|pull|checkout)\b[^\n]*(?:refs/pull/|pull/)")
GATE = re.compile(r"author_association|github\.(?:actor|triggering_actor)\s*==|github\.event\.\S*\.user\.login\s*==|"
                  r"head\.repo\.(?:full_name|fork)|getCollaboratorPermissionLevel|collaborators/|event\.label\.name")
AGENTS = re.compile(r"^(?:anthropics/claude-code\S*|openai/codex-action|google-github-actions/run-gemini-cli|google-gemini/\S+|actions/ai-inference)@", re.I)
SHA = re.compile(r"@[0-9a-f]{40}$")
# From these releases on, actions/checkout refuses a fork's code on these two events (a moving `@v4` has it too).
REFUSES_ON = {"pull_request_target", "workflow_run"}
REFUSES_FROM = {2: (8,), 3: (7,), 4: (4,), 5: (1,), 6: (1,), 7: (0,)}
DOWNLOAD = re.compile(r"\b(?:curl|wget)\b[^|;&\n]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b")


def refuses_forks(uses: str, line: str, with_: dict, events: set) -> bool:
    """Whether this checkout step stops by itself when the pull request comes from a fork."""
    if not uses.startswith("actions/checkout@") or events - REFUSES_ON or str(with_.get("allow-unsafe-pr-checkout") or "").lower() not in ("", "false"):
        return False
    ref = uses.rsplit("@", 1)[1]
    if SHA.search(uses):  # the version is only known from the comment behind it
        ref = (re.search(r"#\s*(v\d[\d.]*)", line) or [ref, ""])[1]
    m = re.fullmatch(r"v(\d+)(?:\.(\d+))?(?:\.\d+)?", ref)
    if not m:
        return False
    major = int(m[1])
    return major > 7 or major in REFUSES_FROM and (m[2] is None or (int(m[2]),) >= REFUSES_FROM[major])


class File:
    def __init__(self, path: str, text: str, locked: bool):
        self.path, self.locked, self.found, self.lines = path, locked, [], text.splitlines()
        doc = parse(text)
        self.doc = doc if isinstance(doc, dict) else {}
        on = self.doc.get("on") or self.doc.get("true") or {}
        self.on = {str(x) for x in (on if isinstance(on, (list, dict)) else [on])}
        self.env = self.doc.get("env")
        self.check()

    def add(self, level: str, line: int, what: str, do: str) -> None:
        if (level, line, what) not in [(f["level"], f["line"], f["what"]) for f in self.found]:
            self.found.append({"level": level, "file": self.path, "line": line, "what": what, "do": do})

    def check(self) -> None:
        if isinstance(self.doc.get("runs"), dict):  # a composite action: who starts it is not known here
            self.steps(self.doc["runs"].get("steps"), {}, {"MEDIUM", "action"}, [], False)
            return
        jobs = self.doc.get("jobs")
        if not isinstance(jobs, dict):
            raise Unreadable("no jobs in it")
        top = self.doc.get("permissions")
        without = [n for n, j in jobs.items() if isinstance(j, dict) and "permissions" not in j]
        if top is None and without:
            self.add("BASIC", without[0].line, f"no `permissions:` for job {', '.join(map(str, without[:4]))}: the token gets the repository's default, which may be write",
                     "Add `permissions: { contents: read }` at the top, and more only in the job that needs it.")
        for name, job in jobs.items():
            if isinstance(job, dict):
                self.job(name, job, top)

    def job(self, name: Text, job: dict, top) -> None:
        perms = job.get("permissions", top)
        writes = perms == "write-all" or isinstance(perms, dict) and any(v == "write" for v in perms.values())
        if perms == "write-all":
            self.add("BASIC", name.line, f"job {name} has `permissions: write-all`", "Name only the permissions it needs.")
        text = flat(job)
        power = writes or "secrets." in text or job.get("secrets") == "inherit" or perms is None
        gated = bool(GATE.search(str(job.get("if") or "")))
        strong, weak = self.on & STRONG, self.on & WEAK
        if weak and re.search(r"self-hosted", flat(job.get("runs-on"))):
            self.add("MEDIUM", name.line, f"job {name} runs pull requests on your own machine (self-hosted): a fork's code can stay on it",
                     "Use GitHub's runners for pull requests, or keep approval required for every outside contributor.")
        if job.get("uses"):
            self.uses(job["uses"], power, reusable=True)
            if job.get("secrets") == "inherit" and not str(job["uses"]).startswith("./"):
                self.add("MEDIUM", job["uses"].line, "`secrets: inherit` hands every secret to a workflow in another repository", "Pass only the secrets it needs, by name.")
        self.steps(job.get("steps"), job, strong or weak, [self.env, job.get("env")], gated, power)
        if {"issue_comment"} & self.on and not gated and job.get("steps") and power and not GATE.search(text):
            self.add("MEDIUM", name.line, f"job {name} starts on any comment, and nothing checks who wrote it",
                     "Add `if: contains(fromJSON('[\"OWNER\",\"MEMBER\",\"COLLABORATOR\"]'), github.event.comment.author_association)`.")

    def steps(self, steps, job: dict, events: set, envs: list, gated: bool, power: bool = True) -> None:
        strong = events & STRONG
        level = "HIGH" if strong and not gated else "MEDIUM"
        who = f"on `{', '.join(sorted(events - {'MEDIUM', 'action'}))}`" if events - {"MEDIUM", "action"} else ""
        outside_env = {}
        for env in envs:
            outside_env.update({k: v for k, v in (env.items() if isinstance(env, dict) else ()) if OUTSIDE.search(str(v))})
        fork_code, refused = 0, False
        for step in steps if isinstance(steps, list) else []:
            if not isinstance(step, dict):
                continue
            uses, cond = step.get("uses") or Text(""), str(step.get("if") or "")
            with_ = step.get("with") if isinstance(step.get("with"), dict) else {}
            here = {**outside_env, **{k: v for k, v in (step["env"].items() if isinstance(step.get("env"), dict) else ()) if OUTSIDE.search(str(v))}}
            step_level = "MEDIUM" if GATE.search(cond) else level
            for code in (step.get("run"), with_.get("script") if "github-script" in uses else None):
                if not code:
                    continue
                if events:
                    self.expressions(code, here, step_level, who)
                if DOWNLOAD.search(code):
                    self.add("BASIC", code.line + code[:DOWNLOAD.search(code).start()].count("\n"), "runs a downloaded script without checking it", "Download a fixed version and compare its checksum first.")
            if uses:
                self.uses(uses, power)
            if AGENTS.match(uses):
                self.agent(uses, with_, strong, step_level)
            if not strong - {"fork", "watch"}:
                continue
            takes_pr = "actions/checkout" in uses and (PR_HEAD.search(str(with_.get("ref") or "")) or PR_HEAD.search(str(with_.get("repository") or "")))
            if takes_pr or FETCHES_PR.search(str(step.get("run") or "")):
                if fork_code >= 0:
                    fork_code = (uses or step["run"]).line
                    refused = bool(takes_pr) and refuses_forks(uses, self.lines[uses.line - 1], with_, strong - {"fork", "watch"})
            elif fork_code > 0 and (step.get("run") or uses.startswith("./") or uses.startswith("actions/setup-") and with_.get("cache")):
                ran = f"takes the code of a pull request {who}, then line {(step.get('run') or uses).line} runs with it: "
                self.add("MEDIUM" if refused else step_level, fork_code,
                         ran + ("this version of actions/checkout refuses a fork's code, so the job fails for outsiders; `allow-unsafe-pr-checkout` or another way to fetch it would hand them the token and secrets"
                                if refused else "a fork's code gets this repository's token and secrets"),
                         "Build and test in a `pull_request` workflow. Do what needs secrets in a second one on `workflow_run`, which never runs the pull request's code.")
                fork_code = -fork_code  # said once per job
        if fork_code > 0:
            self.add("MEDIUM", fork_code, f"takes the code of a pull request {who}, where secrets are available; no later step was seen running it",
                     "Check that nothing reads configuration or scripts from it, or use `pull_request`.")

    def expressions(self, code: Text, env: dict, level: str, who: str) -> None:
        for m in EXPR.finditer(code):
            inner = m[1]
            via = re.search(r"\benv\.(\w+)", inner)
            bad = OUTSIDE.search(inner)
            if via and via[1] in env:
                bad = OUTSIDE.search(str(env[via[1]]))
            if not bad or re.fullmatch(r"\s*(?:contains|startsWith|endsWith)\(.*\)\s*", inner, re.S):
                continue
            line = code.line + code[:m.start()].count("\n")
            name = re.sub(r"\W+", "_", bad[0].rsplit(".", 1)[-1]).upper()
            self.add(level, line, f"puts `{bad[0]}` into the script itself {who}: whoever writes that text can run commands".replace("  ", " "),
                     f"Set `env: {name}: ${{{{ {bad[0]} }}}}` on the step and use \"${name}\" in the script.")

    def uses(self, uses: Text, power: bool, reusable: bool = False) -> None:
        name = str(uses)
        if name.startswith("./") or SHA.search(name) or "@sha256:" in name:
            return
        owner = name.split("/")[0].lower()
        if owner in ("actions", "github") or name.startswith("docker://") and power is False:
            return
        if self.locked and not reusable and not name.startswith("docker://"):
            return  # .github/workflows/actions.lock fixes it
        ref = name.rsplit("@", 1)[-1] if "@" in name else ""
        moving = ref in ("main", "master", "latest", "") or name.startswith("docker://") and ":" not in name[9:]
        self.add("MEDIUM" if power and moving else "BASIC", uses.line,
                 f"`{name}` is not fixed to a commit" + (", so its owner can change what runs here, with this job's secrets or token" if power else ""),
                 "Use the full commit SHA with the version in a comment, or a lockfile (`gh actions-lock`).")

    def agent(self, uses: Text, with_: dict, strong: set, level: str) -> None:
        for k, v in with_.items():
            if re.search(r"allow\w*users|allow-users|allowed_non_write_users|allowed_bots", str(k)) and "*" in str(v):
                self.add("MEDIUM", k.line, f"`{k}: \"*\"` lets anyone talk to the AI agent that runs here", "List the people who may start it.")
            if OUTSIDE.search(str(v)) and strong:
                self.add("MEDIUM", k.line, f"text from outside goes into the AI agent's `{k}`: it can carry instructions for the agent",
                         "Check which tools, token and secrets the agent has here. Give it read access only, and treat its output as untrusted.")


def flat(node) -> str:
    if isinstance(node, dict):
        return "\n".join(f"{k}: {flat(v)}" for k, v in node.items())
    return "\n".join(map(flat, node)) if isinstance(node, list) else str(node or "")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.all and a.base:
        ap.error("--all and --base do not go together")
    try:
        os.chdir(git("rev-parse", "--show-toplevel").strip())
        files = {f for f in git("ls-files", "-co", "--exclude-standard", "-z").split("\0") if FILES.search(f) and "node_modules/" not in f and Path(f).is_file()}
        mode = "every workflow"
        if not a.all:
            base = base_ref(a.base)
            files &= set(git("diff", "--name-only", "-z", base).split("\0")) | set(git("ls-files", "-o", "--exclude-standard", "-z").split("\0"))
            mode = f"changes since {base[:9]}"
    except ValueError as exc:
        print(f"workflows: {exc}", file=sys.stderr)
        return 2
    locked = Path(".github/workflows/actions.lock").is_file()
    found, unread = [], []
    for path in sorted(files):
        try:
            found += File(path, Path(path).read_text(encoding="utf-8"), locked).found
        except (Unreadable, UnicodeDecodeError, OSError) as exc:
            unread.append(f"{path}: {exc}")
    found.sort(key=lambda f: (RANK[f["level"]], f["file"], f["line"]))
    if a.json:
        print(json.dumps({"mode": mode, "files": sorted(files), "findings": found, "not_checked": unread}, indent=1))
    else:
        print(f"workflows: {mode} · {len(files)} file(s) read" + (" · actions.lock present" if locked else ""))
        for f in found:
            print(f"{f['level']:<6} {f['file']}:{f['line']} {f['what']}\n       {f['do']}")
        for u in unread:
            print(f"NOT CHECKED {u}")
        n = {k: sum(f["level"] == k for f in found) for k in RANK}
        print(f"workflows: {n['HIGH']} high, {n['MEDIUM']} medium, {n['BASIC']} basic" + (f", {len(unread)} file(s) not checked" if unread else ""))
    return 1 if any(f["level"] == "HIGH" for f in found) else 3 if unread else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
