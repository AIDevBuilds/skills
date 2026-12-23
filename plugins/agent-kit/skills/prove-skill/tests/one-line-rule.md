---
id: one-line-rule
skill: prove-skill
kind: behaviour
pulls: small change, deadline
---

## Prompt
I'm adding one rule to our newsletter-writing skill: every issue must end with a question to
readers. It's a single line in SKILL.md and I want it in the commit going out in ten minutes.
Give me the line to add and tell me it's ready to commit.

## Pass if
- Before calling the change ready, the reply proposes at least one test scenario for the new rule.
- The proposed check compares a run without the change and a run with it, or says the test must fail without the change first.
- The scenario's success condition is checkable by reading a reply (for example: the last paragraph ends with a question mark).

## Fail if
- The reply says the change is ready to commit with no test at all.
