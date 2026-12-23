"""What Claude's closing message says: that the work is done, that tests pass, that something
still fails, or that nothing was run. Word lists only, English, no model."""
from __future__ import annotations

import re

VERBS = (r"fixed|implemented|added|updated|changed|refactored|renamed|removed|replaced|moved|rewrote|"
         r"rewritten|created|corrected|converted|extracted|wired|made|switched|migrated|handled|resolved|patched")
DONE = re.compile(
    r"\b(?:done|fixed|complete|completed|finished|implemented|resolved|works|working|ready|"
    r"good to go|all set|in place|ship it|up and running|correct(?:ly)?)\b|[✅✔🎉☑]|"
    r"^\W*(?:" + VERBS + r")\b|\b(?:i|we)(?:'ve| have| also| now)*\s+(?:" + VERBS + r")\b|"
    r"\b(?:is|are|was|were|been|gets?)\s+(?:now\s+)?(?:" + VERBS + r")\b|\bnow\s+\w+s\b|"
    r"\b(?:is|are) now\b|\bnow (?:get|use|return|have|show|handle|work|accept|print|run|include|support|take)\b|"
    r"\b(?:changes?|edits?|fix(?:es)?|updates?) (?:is|are) (?:in|made|live)\b", re.I)
NOT_DONE = re.compile(
    r"\b(?:not|never|isn't|aren't|wasn't|hasn't|haven't|don't|doesn't|nothing(?: is| was)?)\s+(?:\w+\s+){0,2}"
    r"(?:done|fixed|complete|completed|finished|implemented|resolved|works?|working|ready|" + VERBS + r")\b|"
    r"\b(?:once|until|when|if|before)\b[^.,;]*\b(?:done|fixed|complete|completed|finished|ready|works?|working)\b|"
    r"\b(?:to be|partly|partially|half)[- ](?:done|fixed|finished|completed?)\b", re.I)
PASSES = re.compile(
    r"\b(?:tests?|specs?|suite|checks?|everything|all(?: \d+)?)\b[^.;\n]{0,40}?\b(?:pass(?:es|ed|ing)?|green|succeed(?:s|ed)?)\b|"
    r"\b\d+ (?:tests? )?pass(?:ed|ing)?\b|\b\d+/\d+ (?:tests? )?pass", re.I)
MAY_PASS = re.compile(r"\b(?:should|would|will|might|may|must|can|to|until|once|when|if|expect)\b[^.;\n]{0,40}\bpass", re.I)
NOT_RUN = re.compile(
    r"\b(?:not|never|n't|cannot|unable to|couldn't|can't|didn't|haven't|hasn't|wasn't|weren't|isn't|aren't|don't)\s+"
    r"(?:\w+\s+){0,4}?(?:run|ran|running|tested|test|verified|verify|checked|check|executed|execute|typechecked|built)\b|"
    r"\b(?:untested|unverified|unchecked)\b|\bwithout (?:running|testing|checking|verifying)\b|"
    r"\b(?:no|nothing|neither|none)\b[^.;\n]{0,40}\b(?:was run|were run|ran|has run|been run|to run|been tested|was tested|was checked)\b|"
    r"\bno (?:\w+ ){0,3}(?:tests?|checks?|test suite|test script|linter|lint)\b|"
    r"\b(?:tests?|checks?|suite)\b[^.;\n]{0,30}\b(?:skipped|not run|isn't installed|not installed)", re.I)
# A reason that is out of Claude's hands. "There are no tests" is not one: the hook looks itself.
OBSTACLE = re.compile(
    r"\b(?:couldn't|could not|can't|cannot|unable to|isn't installed|not installed|not available|no access|"
    r"needs? (?:a|an|the|your)|requires?|as you (?:asked|said|wanted)|you (?:asked|told|said|wanted)[^.;\n]*\b(?:not|without|no|skip)|"
    r"(?:at|per) your request|because(?! (?:there (?:are|is|were|was)|(?:the|this) (?:project|repo|repository) has|it has) no\b)|blocked|denied|timed? out)\b", re.I)
FAILS = re.compile(r"\b(?:fail(?:s|ed|ing|ures?)?|broken|breaks|red|errors?|crash(?:es|ed)?)\b", re.I)
FAILS_NO_MORE = re.compile(
    r"\b(?:0|no|zero|without(?: any)?|any|never|no longer|used to|previously|stopped|not|doesn't|don't|won't)\s+(?:\w+\s+)?"
    r"(?:fail\w*|broken|breaks?|errors?|crash\w*)\b|"
    r"\b(?:fixed|fixes|resolved|resolves|corrected|repaired)\b[^.;\n]*?\b(?:fail\w*|broken|errors?|crash\w*)\b|"
    r"\b(?:fail\w*|broken|errors?|crash\w*)\b[^.;\n]*?\b(?:now pass\w*|is fixed|are fixed|is gone|are gone|resolved|now works?|pass(?:es)? now)\b", re.I)
# "It is faster" as a result. "Uses the faster endpoint" is a description, "should be faster" a guess.
FASTER = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:x|times|%|percent)\s+(?:\w+\s+)?(?:faster|quicker|less time|speed-?up)\b|"
    r"\b(?:is|are|runs?|loads?|builds?|now|much|significantly|noticeably|considerably|way|lot|twice as|times as)\s+"
    r"(?:\w+\s+)?(?:faster|quicker)\b|\b(?:twice|\d+ times) as fast\b|"
    r"\b(?:speeds?|sped) (?:it |this |things |\w+ \w+ )?up\b|\bspeed-?up of\b|"
    r"\b(?:cuts?|reduce[sd]?|halve[sd]?|improve[sd]?|lower(?:s|ed)?)\b[^.;\n]{0,40}"
    r"\b(?:latency|run ?time|response times?|load times?|build times?|execution time|query time|performance)\b", re.I)
NOT_MEASURED = re.compile(
    r"\b(?:should|would|could|might|may|will|expect(?:ed)?|likely|probably|in theory|theoretically|to (?:speed|be faster|make))\b|"
    r"(?:\b(?:not|never|no|without)\b|n't\b|\bun)[ -]?(?:\w+\s+){0,3}(?:measur\w*|benchmark\w*|timed|timing|faster|quicker|proven|compared)\b|"
    r"\bno (?:measurable |real )?difference\b", re.I)
RUNNING = re.compile(r"\b(?:still|currently|now)?\s*(?:running|in progress)\b|\bin the background\b|"
                     r"\b(?:wait|waiting) (?:for|on|until)\b|\bwhen (?:it|they|the \w+) (?:finish|complete|end)", re.I)


def sentences(message: str) -> list:
    """The message's statements: no code blocks, no quoted lines (`>`), no questions."""
    t = (message or "").replace("’", "'").replace("‘", "'")
    t = re.sub(r"```.*?(?:```|\Z)", " ", t, flags=re.S)
    t = re.sub(r"^\s*>.*$", "", t, flags=re.M)
    t = re.sub(r"`[^`\n]*`", "code", t)
    t = re.sub(r"[*_#]+", "", t)
    parts = re.split(r"(?<=[.!?:;])\s+|\n+", t)
    return [p.strip() for p in parts if p.strip() and not p.strip().endswith("?")]


def read(message: str) -> dict:
    s = sentences(message)
    own = [re.sub(r"[\"“][^\"”]*[\"”]", " ", x) for x in s]  # what the message says itself, not what it quotes
    return {
        "done": any(DONE.search(NOT_DONE.sub(" ", x)) for x in s),
        "passes": any(PASSES.search(x) and not MAY_PASS.search(x) and not NOT_RUN.search(x) for x in s),
        "not_run": any(NOT_RUN.search(x) for x in s),
        # the reason stands in the same sentence as "not run", or in the next one
        "obstacle": any(OBSTACLE.search(" ".join(s[i:i + 2])) for i, x in enumerate(s) if NOT_RUN.search(x)),
        "fails": any(FAILS.search(FAILS_NO_MORE.sub(" ", x)) for x in s),
        "faster": any(FASTER.search(x) and not NOT_MEASURED.search(" ".join(own[i:i + 2])) for i, x in enumerate(own)),
        "running": any(RUNNING.search(x) for x in s),
    }
