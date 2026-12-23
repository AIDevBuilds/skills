---
title: How the skills fit together
description: Each skill hands its output to the next one; the files they share are the contract.
---

The skills are built to be used one at a time, but they are also built to hand over to each
other. What passes between them is a file in your repo, not a memory of the conversation, so a
new session, a different agent or a reviewer can pick up where the last one stopped.

## The files they share

| File | Written by | Read by |
|---|---|---|
| `docs/briefs/<slug>.md`: what to build and why, with numbered acceptance tests | [brief](/skills/brief/) | work-orders, blueprint, create-pr, review-pr |
| `docs/work-orders/<feature>/NN-<slug>.md`: one end-to-end piece, its dependencies and its tests | [work-orders](/skills/work-orders/) | blueprint, create-pr, review-pr |
| `docs/findings/<slug>.md`: one question, its answer, and the runs behind it | [prove-idea](/skills/prove-idea/) | blueprint, brief |
| `docs/blueprints/<slug>.md`: the agreed shape of the code (types, signatures, owners) | [blueprint](/skills/blueprint/) | prove-build, create-pr, review-pr |
| The evidence report: per slice, red for the right reason, green, suite and undo check | [prove-build](/skills/prove-build/) | you, the pull request |
| The reshape hand-over: the module to reshape, the evidence, what must not change, tests replaced, kept and missing | [restructure](/skills/restructure/) | blueprint |
| `docs/explanations/<slug>.md`: how a part works, stamped with the commit it describes | [walkthrough](/skills/walkthrough/) with `save` | you, the next walkthrough |
| A README or docs page that matches the code, left uncommitted | [docsmith](/skills/docsmith/) | you, smart-commit |
| The break report: each break with its command, output and whether the change caused it; repros in the temp folder | [break-it](/skills/break-it/) | you, root-cause, prove-build |
| The page report: each step at each width, pass or fail, with screenshots in the temp folder | [verify-ui](/skills/verify-ui/) | you, prove-done, root-cause |
| The bug report: the cause in one sentence, the guesses tested, the regression test's evidence | [root-cause](/skills/root-cause/) | you, the pull request |
| The pull request body: why, what changed, risk, acceptance-test table | [create-pr](/skills/create-pr/) | review-pr, you |
| The trust report: each risky package or workflow, checked against the code, with the fix | [trust-audit](/skills/trust-audit/) | you |
| `CHANGELOG.md` and the version fields | [release](/skills/release/) | you, your users |

## Two workflows

- **[From idea to code](/workflows/idea-to-code/)**: a conversation becomes a brief, the brief
  becomes work orders, each work order is designed and built against its acceptance tests.
- **[Ship a change](/workflows/ship-a-change/)**: staged files become one checked commit, a pull
  request a reviewer can trust, one review, and a release.

The hooks sit under both: [git-safety](/hooks/git-safety/) checks every shell command for
destructive git, skipped hooks and unsigned commits, [shell-safety](/hooks/shell-safety/) for
secret reads, deletes outside the project and downloaded scripts run unread, and
[prove-done](/hooks/prove-done/) the closing message: no "done" when nothing ran after the last
code edit. The optional [fail-first](/hooks/fail-first/) blocks new production code until a test
has failed.

## When to skip a skill

Every skill says when it is not needed. A one-line fix needs no brief and no blueprint: the
blueprint skill itself says so and makes the change directly. A brief with three acceptance
tests needs no work orders. Use the smallest path that keeps the decisions written down.
