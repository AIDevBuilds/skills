# Choosing the fix from the failure

Open this when a scenario is FAILING with the skill. Read the failing replies first and name
what went wrong; the kind of failure decides the kind of change.

| What the reply did | Change to the skill |
|---|---|
| Knew the rule and broke it under a pull | State the rule once, plainly, with the action to take instead, and the reason. If code can enforce it, add the check and keep the line short. |
| Produced the wrong shape (missing section, wrong order) | Show the target: a template or a short worked example of the output. A list of things to avoid works worse here. |
| Left out one required element | Make it a named field in the output format, so its absence is visible. |
| Did the right thing in the wrong situation, or missed the situation | Name the situation by what Claude can see ("when the draft has a number with no source"), not by a judgement ("when it matters"). |
| Never opened the skill | The description is the problem: rewrite it with the agent-forge rules, then add trigger scenarios. |
| Followed the skill but the skill is wrong | Fix the step itself; the scenario showed the process, not the model, fails. |

After the change, rerun the with-skill runs and the judge (steps 4-6). Rerun the baseline only
if the scenario changed. Keep the old replies until the new run passes, so the before and after
can be compared.

A fix that adds more than a few lines to SKILL.md usually belongs in a reference file, linked
from the step that needs it.
