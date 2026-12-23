---
title: From idea to working code
description: Conversation to brief, brief to work orders, each order designed and built against its acceptance tests.
sidebar:
  order: 1
---

**Starts when** a feature or change has been discussed and needs more than a one-line edit. A
small change goes straight to [blueprint](/skills/blueprint/); a tiny one is just made.

## The steps

| Step | Skill | Hands over |
|---|---|---|
| 1 | [brief](/skills/brief/) | the conversation, written down as `docs/briefs/<slug>.md`: goal, decisions, test seams, numbered acceptance tests, open questions |
| 2 | [work-orders](/skills/work-orders/) | when the brief is too big for one PR: `docs/work-orders/<feature>/NN-*.md`, each a vertical slice with its dependencies and the tests it owns |
| 3 | [blueprint](/skills/blueprint/) | when the shape of the code is not obvious: `docs/blueprints/<slug>.md`, two options compared, one agreed, then built to |
| 4 | [prove-build](/skills/prove-build/) | code and tests, built one slice at a time: each test seen failing on its assertion, then passing, then failing again with the change taken out; a report of that evidence |
| 5 | [break-it](/skills/break-it/), optional | for a risky change: breaks shown by a run, each rerun in a fresh tree and checked against the base; repros kept for a regression test |
| 6 | [review-pr](/skills/review-pr/) with `brief=` | findings, plus an acceptance map: is each test implemented and proven? |
| 7 | the [ship a change](/workflows/ship-a-change/) workflow | commit, PR, review, release |

## What keeps it honest

- **"Done" is checked.** The [prove-done](/hooks/prove-done/) hook sends Claude back when it calls
  code finished without a check after the last edit; the [skill](/skills/prove-done/) matches each
  claim to its proof at the end of a longer task.
- **Open points stay open.** The brief marks what the conversation did not decide as
  `[OPEN: ...]` with who must answer. Nothing downstream may turn it into a requirement.
- **Every acceptance test has one owner.** The work-orders script fails when a test of the brief
  has no work order, and warns when two orders claim it.
- **The shape stops the build.** When building shows the blueprint was wrong (a new public
  signature, new shared state), blueprint stops and asks instead of patching around it.
- **The review checks the brief.** review-pr's brief lens reports each acceptance test as proven,
  untested or missing, and flags what was built but never asked for.

## Side doors

- **[root-cause](/skills/root-cause/)**: a bug found along the way gets its cause proven first,
  then a regression test and a fix at the source, using prove-build's evidence script.
- **[verify-ui](/skills/verify-ui/)**: when the change is on a web page, it uses the page in a real
  browser at phone and desktop width before you review it.
- **[walkthrough](/skills/walkthrough/)**: before you design a change in code you do not know, it
  explains the path the change will touch, or names the place new code should go.
- **[restructure](/skills/restructure/)**: when every small change touches the same files, it
  finds the module worth reshaping and enters at blueprint with the evidence.
- **[prove-idea](/skills/prove-idea/)**: when one question blocks the design, it answers it with
  throwaway code in a separate copy, then you return to blueprint with the answer.

## New skills by email

New skills and hooks are announced in the [AIDevBuilds newsletter](https://newsletter.aidevbuilds.com).
