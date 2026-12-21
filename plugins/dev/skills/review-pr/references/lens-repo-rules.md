# Lens: repo rules

Question: does the change follow the rules this repo has written down for itself?

This lens checks conformance, not correctness. A bug goes to the bugs lens even when a rule
also covers it.

## Find the rules
Read every written standard that applies to the changed files:
- `CLAUDE.md` and `AGENTS.md` at the root and in each folder on the path to a changed file;
- `CONTRIBUTING.md`, `CODING_STANDARDS.md`, a style guide, `docs/adr/` or `docs/decisions/`;
- `.claude/review-precedents.md`.

Then read the lint and formatter configs (`eslint.config.*`, `.eslintrc*`, `.prettierrc*`,
`ruff.toml`, `pyproject.toml` tool sections, `.editorconfig`, `rustfmt.toml`). Anything those
tools already enforce is not reported here: CI catches it.

When no written standard exists, report only from the baseline below, all as `judgement`, and
say in the summary line that the repo has no written rules.

## What counts
- **hard:** the change breaks a written rule. The finding quotes the rule and names where it
  is written (`CLAUDE.md:42`, `CONTRIBUTING.md` "Imports"). Severity `important`.
- **judgement:** the change matches a baseline pattern below, or a soft guideline ("prefer",
  "try to"). Severity `check`, never higher.

A written repo rule overrides the baseline. When the repo allows something the baseline lists,
do not report it.

Rules about prose apply too: when the diff touches docs, content or UI text, check the repo's
writing rules (banned words or punctuation, required footers, identity values that must come
from config).

## Baseline (used when no repo rule covers the case)
| Id | Pattern | Usual fix |
|---|---|---|
| B1 | A name that says how, not what (`data2`, `handleIt`, `tmpList`) | name it after the role it plays |
| B2 | The same logic written out in two or more places in the diff | one function, both callers use it |
| B3 | A function that reads another module's fields more than its own | move it next to the data it uses |
| B4 | Three or more parameters that always travel together | one type that holds them |
| B5 | A plain string or number standing for a domain idea (`"paid"`, `86400`) | a named constant or type |
| B6 | The same branch on a kind or status repeated in several functions | one place that decides per kind |
| B7 | One small change needing edits in many unrelated files | gather what changes together |
| B8 | Options, hooks or layers added for a case nothing uses yet | remove until a caller needs it |

## Each finding
Add two fields to the shared finding format: `"rule_source"` (where the rule is written, or the
baseline id) and `"kind": "hard" | "judgement"`. The `evidence` quotes the hunk. No rule source,
no finding.

Do not report: bugs, test gaps, security, or anything a configured tool enforces.
