"""Secret locations shell-safety refuses to let a shell command name.

Matched against the command text, not the parsed command, on purpose: an interpreter
one-liner (`python3 -c "open('.env').read()"`) or a redirect (`< .env`) hides the path from
the parser but not from the text. Only paths are matched; no file is ever opened.
"""

from __future__ import annotations

import re

# Committed placeholder files that carry no real values. Removed from the text before the
# patterns run, so `cp .env.example .env` is still caught on the `.env` half.
PLACEHOLDERS = re.compile(
    r"[\w./-]*\.(?:example|template|sample|dist)\b|[\w./~-]*\.pub\b",
    re.IGNORECASE,
)

SECRETS: list[tuple[str, str, str]] = [
    ("S02", r"(?<![\w-])\.env\.(?:local|production|prod|development|dev|staging|test)\b",
     "an environment file"),
    ("S01", r"(?<![\w.-])\.env(?![\w-])", "a .env file"),
    ("S03", r"\bid_(?:rsa|dsa|ecdsa|ed25519)(?:_sk)?\b(?!\.pub)", "an SSH private key"),
    ("S04", r"(?<![\w-])\.ssh/", "the .ssh folder"),
    ("S05", r"(?<![\w-])\.aws/", "AWS credentials"),
    ("S06", r"(?<![\w-])\.gnupg/", "the GnuPG keyring"),
    ("S07", r"(?<![\w-])\.kube/config\b", "a kubeconfig"),
    ("S08", r"\w\.(?:pem|p12|pfx|jks|keystore)\b", "a certificate or key file"),
    ("S09", r"(?<![\w-])\.netrc\b", "a .netrc file"),
    ("S10", r"(?<![\w-])\.git-credentials\b", "stored git credentials"),
    ("S11", r"(?<![\w-])\.(?:npmrc|pypirc)\b", "a package-registry token file"),
    ("S22", r"(?<![\w-])\.credentials\.json\b", "a stored login"),
    ("S12", r"\bcredentials\.json\b", "a credentials file"),
    ("S13", r"\bservice[-_]account[\w-]*\.json\b", "a service-account key"),
    ("S14", r"(?<![\w-])secrets?/", "a secrets folder"),
    ("S15", r"\bprivate[-_]?key[\w-]*\.(?:json|txt|key)\b", "a private key file"),
    ("S16", r"\bclient_secret[\w.-]*\.json\b", "an OAuth client secret"),
    ("S17", r"(?<![\w-])\.docker/config\.json\b", "Docker registry logins"),
    ("S18", r"\bgh/hosts\.ya?ml\b", "the GitHub CLI token"),
    ("S19", r"(?<![\w-])\.config/gcloud/", "Google Cloud credentials"),
    ("S20", r"(?<![\w-])\.azure/", "Azure credentials"),
    ("S21", r"(?<![\w-])\.vault-token\b", "a Vault token"),
    ("S23", r"(?<![\w-])\.terraform\.d/credentials", "Terraform credentials"),
]

ADVICE = ("Credentials must never be read, printed or copied by an agent. To check that a value "
          "is set, test the variable without opening the file: [ -n \"$MY_TOKEN\" ] && echo set. "
          "Committed *.example files are readable and show the expected shape.")


def check(command: str, extra: list[str] | None = None,
          allow: list[str] | None = None) -> tuple[str, str] | None:
    """(rule id, what it names) for the first secret the command names, else None.

    `extra` adds patterns (ids S90 and up); `allow` removes matching text first.
    """
    text = PLACEHOLDERS.sub(" ", command)
    for pattern in allow or []:
        try:
            text = re.sub(pattern, " ", text)
        except re.error:
            continue
    rules = list(SECRETS) + [(f"S{90 + i}", p, "a path listed in .claude/shell-safety.json")
                             for i, p in enumerate(extra or [])]
    for rule_id, pattern, label in rules:
        try:
            if re.search(pattern, text, re.IGNORECASE):
                return rule_id, label
        except re.error:
            continue
    return None
