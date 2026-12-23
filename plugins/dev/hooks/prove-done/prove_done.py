#!/usr/bin/env python3
"""prove-done: "done" needs a check that ran after the last code edit. On by default.

One script for four hook events (it reads hook_event_name from the payload on stdin):
  PostToolUse / PostToolUseFailure  Edit|Write|MultiEdit|Bash
              records code edits and checks (tests, lint, types, build, running the code)
  Stop        compares Claude's closing message with that record and may send it back
  SessionEnd  deletes the record

At Stop, when code changed since the last time a turn was let through:
  message claims nothing                                    -> pass
  a check ran after the last edit and passed                -> pass
  no check after the last edit, message says so             -> pass; but back to Claude once when
                                                               the project has its own checks and
                                                               no reason is given
  no check after the last edit, message claims done         -> back to Claude
  message says tests pass, but no test ran since the edit   -> back to Claude
  message says it is faster, but no comparison of old and
  new ran since the edit, or it did not say FASTER          -> back to Claude once
  a check failed and the message names a failure            -> pass
  a check failed and the message does not                   -> back to Claude
  the check is still running in the background              -> pass only if the message says so
At most two times per turn, then the turn ends and the user sees a note. Subagents are not
stopped, but their edits and checks count.

No transcript, no model call, no network. Turn off: PROVE_DONE=0, or {"on": false} in
.claude/prove-done.json. Optional keys there: "checks" (regular expressions, more commands that
count), "code" and "ignore" (glob patterns). Always exits 0.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from fnmatch import fnmatch
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "fail-first")]
import checks  # noqa: E402
import claims  # noqa: E402
import fail_first  # noqa: E402
import runs  # noqa: E402

CODE_EXT = fail_first.SOURCE_EXT | {".sh", ".bash", ".zsh", ".sql", ".astro", ".dart", ".lua"}
IGNORE = ["docs/*", ".claude/*", "node_modules/*", "*/node_modules/*"]
HASH_COMMENTS = {".py", ".rb", ".sh", ".bash", ".zsh", ".ex", ".exs"}
MAX_BLOCKS = 2
AB_RUN = HERE.parent.parent / "skills" / "prove-done" / "scripts" / "ab_run.py"
SLACK = 0.5  # seconds between a tool finishing and its hook starting


# ---------- settings ----------

def config(root: Path) -> dict:
    try:
        data = json.loads((root / ".claude" / "prove-done.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def is_on(cfg: dict) -> bool:
    if os.environ.get("PROVE_DONE", "").strip().lower() in ("0", "off", "false", "no"):
        return False
    return cfg.get("on") is not False


# ---------- the record: one JSON line per event, so parallel hooks cannot overwrite each other ----------

def log_path(session_id: str) -> Path:
    base = Path(os.environ.get("PROVE_DONE_STATE") or Path(tempfile.gettempdir()) / "prove-done")
    return base / (re.sub(r"[^\w-]", "_", session_id or "no-session")[:80] + ".jsonl")


def add(session_id: str, **event) -> bool:
    p = log_path(session_id)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            f.write(json.dumps(event) + "\n")
        return True
    except OSError:
        return False


def since_last_pass(session_id: str) -> list:
    out = []
    try:
        lines = log_path(session_id).read_text().splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        out = [] if e.get("type") == "passed" else out + [e]
    return out


# ---------- the recorder ----------

def in_temp(p: Path) -> bool:
    tops = {Path(tempfile.gettempdir()).resolve(), Path("/tmp").resolve()}
    return any(t == p or t in p.parents for t in tops)


def code_file(path: str, cwd: Path, cfg: dict) -> str | None:
    """The file's path inside its project when it is code this session is responsible for."""
    if not path:
        return None
    p = Path(path)
    p = (p if p.is_absolute() else cwd / p).resolve()
    home = fail_first.repo_root(str(cwd)) or cwd
    root = home if home in p.parents else fail_first.repo_root(str(p.parent))
    if root is None:
        return None
    if root != home and (in_temp(p) or (root / ".git").is_file()):
        return None  # scratch, or a worktree another agent works in
    rel = p.relative_to(root).as_posix()

    def match(globs):
        return any(fnmatch(rel, g) or fnmatch(p.name, g) for g in globs)
    if match(cfg.get("ignore", [])) or match(IGNORE):
        return None
    return rel if p.suffix in CODE_EXT or match(cfg.get("code", [])) else None


def only_comments(path: str, response) -> bool:
    """True when every changed line is blank or a whole-line comment."""
    patch = response.get("structuredPatch") if isinstance(response, dict) else None
    lines = [l[1:].strip() for h in patch or [] for l in h.get("lines", []) if l[:1] in "+-"]
    mark = "#" if Path(path).suffix in HASH_COMMENTS else "--" if path.endswith((".sql", ".lua")) else "//"
    return bool(lines) and all(not l or l.startswith(mark) for l in lines)


def shell_edits(command: str, cwd: Path, started: float, cfg: dict) -> list:
    """Code files a shell command wrote. The command only suggests names (it may quote a path it
    does not write, or have changed folder first), so the file's modified time decides."""
    folders = [cwd]
    for m in re.finditer(r"(?:^|[;&|(\n])\s*cd\s+(\"[^\"]+\"|'[^']+'|[^\s;&|)]+)", command):
        folders.append(folders[-1] / os.path.expanduser(m.group(1).strip("'\"")))
    found = []
    for target in fail_first.shell_targets(command):
        for folder in folders:
            p = folder / target
            try:
                fresh = p.stat().st_mtime >= started - 2 * SLACK
            except OSError:
                continue
            rel = code_file(str(p), cwd, cfg) if fresh else None
            if rel:
                found.append(rel)
    return list(dict.fromkeys(found))


def record(d: dict, cwd: Path, cfg: dict) -> None:
    sid, tool = d.get("session_id", ""), d.get("tool_name")
    ti, resp = d.get("tool_input") or {}, d.get("tool_response")
    failed = d.get("hook_event_name") == "PostToolUseFailure"
    now = time.time()
    if tool in ("Edit", "Write", "MultiEdit"):
        path = ti.get("file_path", "")
        rel = None if failed else code_file(path, cwd, cfg)
        if rel and not only_comments(path, resp):
            add(sid, type="edit", at=now, path=rel)
        return
    if tool != "Bash":
        return
    command = ti.get("command", "")
    started = now - (d.get("duration_ms") or 0) / 1000
    written = shell_edits(command, cwd, started, cfg)
    for rel in written:
        add(sid, type="edit", at=started, path=rel)
    resp = resp if isinstance(resp, dict) else {}
    if d.get("is_interrupt") or resp.get("interrupted"):
        return
    said = checks.comparison(command, "\n".join([str(d.get("error") or "")] + [str(resp.get(k) or "") for k in ("stdout", "stderr")]))
    if said:
        add(sid, type="compare", at=started, result=said)
        if said == "INCONCLUSIVE":
            return  # says nothing about the code, good or bad
        add(sid, type="check", at=started, kind="run", scope=[], cmd=runs.strip_settings(command)[:200], result="green")
        return
    found = checks.find(command, cfg.get("checks", []))
    if not found or (found[0] == "run" and written):
        return  # a script that writes the source is the edit, not its proof
    kind, scope = found
    run = {"type": "check", "at": started, "kind": kind, "scope": scope,
           "cmd": runs.strip_settings(command)[:200]}
    task = resp.get("backgroundTaskId")
    if task and kind != "run":
        run.update(result="pending", task=task, output=resp.get("backgroundOutputPath"))
    elif failed:
        err = str(d.get("error") or "")
        m = re.match(r"Exit code (\d+)", err)
        run["result"] = checks.verdict(kind, int(m.group(1)) if m else 1, checks.last_run_only(command, err))
    else:
        out = "\n".join(str(resp.get(k) or "") for k in ("stdout", "stderr"))
        run["result"] = checks.verdict(kind, 0, checks.last_run_only(command, out))
    add(sid, **run)


# ---------- the gate ----------

def finish_background(run: dict, still_running: set) -> dict:
    """Reads the result of a background check once it has ended."""
    if run.get("result") != "pending" or run.get("task") in still_running:
        return run
    try:
        text = Path(run.get("output") or "").read_text(errors="replace")[-20000:]
    except OSError:
        text = ""
    return dict(run, result=checks.verdict(run["kind"], None, text) if text.strip() else "green")


def still_red(ran: list) -> list:
    """Failed checks that nothing since has cleared. A failing test run is cleared by a green run
    of the same tests or the whole suite, not by a green run of a few others."""
    red = []
    for r in ran:
        if r["result"] == "green":
            red = [x for x in red if x["kind"] != r["kind"] or
                   (x["result"] == "red" and r["scope"] and not set(x["scope"] or ["*"]) <= set(r["scope"]))]
        elif r["result"] in ("red", "error"):
            red.append(r)
    return red


class Speed(str):
    """A reason about speed: asked once per turn, because five runs of each side may be out of reach."""


def problem(events: list, message: str, still_running: set, root: Path) -> str | None:
    """Why this turn may not end yet, or None."""
    edits = [e for e in events if e.get("type") == "edit"]
    if not edits:
        return None
    said = claims.read(message)
    if not (said["done"] or said["passes"] or said["not_run"] or said["faster"]):
        return None
    last = edits[-1]
    ran = [finish_background(c, still_running) for c in events
           if c.get("type") == "check" and c["at"] + SLACK >= last["at"]]
    ran = [r for r in ran if r["result"] != "none"]
    files = list(dict.fromkeys(e["path"] for e in edits))
    changed = ", ".join(files[-3:]) + (f" and {len(files) - 3} more" if len(files) > 3 else "")
    own = checks.suggest(root)
    hint = f" This project has: {', '.join(f'`{c}`' for c in own)}." if own else ""
    pending = [r for r in ran if r["result"] == "pending"]
    red = still_red([r for r in ran if r["result"] != "pending"])
    if red and not said["fails"]:
        r = red[-1]
        return (f"your message reads as finished, but the last {r['kind']} run failed: `{r['cmd'][:120]}`. "
                "Fix it and run it again, or say plainly what still fails and why.")
    if pending and not said["running"]:
        return (f"`{pending[-1]['cmd'][:120]}` is still running in the background. Wait for its result, "
                "or say that it is still running.")
    if red or pending:
        return None
    if said["faster"] and not any(e.get("why") == "speed" for e in events):
        compared = [e["result"] for e in events if e.get("type") == "compare" and e["at"] + SLACK >= last["at"]]
        if not compared or compared[-1] not in ("FASTER", "ran"):
            was = f"the last comparison said {compared[-1]}" if compared else "no comparison of the old and the new code ran"
            how = f"`python3 {AB_RUN} run --a \"<old>\" --cwd-a <old copy> --b \"<new>\"` runs both in turns" if AB_RUN.exists() \
                else "Run the old and the new code in turns, at least 5 times each"
            return Speed(f"your message says it is faster, but {was} after the last change to {last['path']}. "
                         f"One run of each side proves nothing. {how}. Report that result, or say that the speed was not measured.")
    if said["passes"] and not said["not_run"] and not any(r["kind"] in ("test", "check") for r in ran):
        other = f" ({ran[-1]['kind']} ran, which is not a test)" if ran else ""
        if not (ran and not re.search(r"\b(?:tests?|specs?|suite)\b", message, re.I)):
            return (f"your message says tests pass, but no test ran after the last change to {last['path']}"
                    f"{other}.{hint} Run them, or say which run you mean and that it came before the change.")
    if ran:
        return None
    if said["not_run"]:
        if not own or said["obstacle"] or any(e.get("type") == "block" for e in events):
            return None
        return (f"code changed in this turn ({changed}) and you say it was not checked, but it can be.{hint} "
                "Run the one that covers this change and report its result, also if it fails. If there is a "
                "reason not to (the user asked you not to, it needs something you do not have), say that instead.")
    return (f"code changed in this turn ({changed}) and nothing was run after the last edit, so the message "
            f"claims more than was checked.{hint} Run the check that shows this change works and report "
            "its result. If nothing can be run, say that it was not run and why.")


def stop(d: dict, root: Path) -> None:
    sid = d.get("session_id", "")
    events = since_last_pass(sid)
    if not events:
        return
    running = {t.get("id") for t in d.get("background_tasks") or [] if t.get("status") in (None, "running", "pending")}
    why = problem(events, d.get("last_assistant_message") or "", running, root)
    blocks = sum(e.get("type") == "block" for e in events)
    if why and blocks < MAX_BLOCKS and add(sid, type="block", at=time.time(), why="speed" if isinstance(why, Speed) else ""):
        print(json.dumps({"decision": "block", "reason": "prove-done: " + why + " Then close with one "
                          "message that stands alone: what changed, and what the check showed."}))
        return
    if why:
        print(json.dumps({"systemMessage": "prove-done: Claude ended this turn without proof: " +
                          why.split(". ")[0].rstrip(".") + "."}))
    if not any(e.get("result") == "pending" and e.get("task") in running for e in events):
        add(sid, type="passed", at=time.time())


def main() -> int:
    try:
        d = json.load(sys.stdin)
    except ValueError:
        return 0
    try:
        cwd = Path(d.get("cwd") or ".").resolve()
        root = fail_first.repo_root(str(cwd)) or cwd
        cfg = config(root)
        if not is_on(cfg):
            return 0
        event = d.get("hook_event_name")
        if event in ("PostToolUse", "PostToolUseFailure"):
            record(d, cwd, cfg)
        elif event == "Stop":
            stop(d, root)
        elif event == "SessionEnd":
            log_path(d.get("session_id", "")).unlink()
    except FileNotFoundError:
        pass
    except Exception as e:  # a broken hook must never stop work
        print(f"prove-done: internal error, nothing blocked ({type(e).__name__}: {e})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
