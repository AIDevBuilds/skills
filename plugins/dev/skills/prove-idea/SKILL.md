---
name: prove-idea
description: Use when the user wants to try something out before it is designed or built - "try it first", a spike, a prototype, "will this library work for us", "does this logic hold up", "show me a few layouts". Throwaway code in a separate copy, an answer with evidence, no project code changed.
---

# Answer one question with throwaway code

Some questions cannot be settled by talking: whether a library copes with the real data, whether
the states of an order make sense, which layout works. The cheap way is to try it in code meant to
be thrown away. The usual ways it goes wrong: the question was never written down, so any result
looks like a yes; the quick hack ends up in the product; nobody records the answer. This skill
fixes the question first, keeps the code out of the project, and ends with an answer.

Arguments: the question, or nothing (take the open one from the conversation or the brief).

The script: `python3 <skill folder>/scripts/prove_idea.py`, run from the repository (the skill
folder is the folder holding this file).

## Steps

### 1. Fix the question and what decides it
Write one question, answerable with yes, no or a choice, and the rule that decides it, before any
code: "yes if 10,000 rows export in under 2 seconds and accents survive". Take limits from the
brief or the user; one you made up is marked as yours. Several questions: take the one that would
change the design most, and list the others. If reading the documentation or the code settles it,
answer now and skip the rest.
Pick the kind:
- **works**: will it do the job? A library, an API, speed, a limit.
- **logic**: do these states and rules hold up? Orders, permissions, bookings, retries.
- **look**: which layout is right? Only for pages.
Done when: question, rule and kind are shown to the user. Go on without waiting, unless the rule
depends on a number only they know.

### 2. Make the copy
`prove_idea.py start <slug> --kind <kind> --question "..." --rule "..."`. It prints the folder of
a separate copy of the repository. Every file of this skill's work goes there. Add
`--with-changes` when the question is about code not committed yet, and `--new-packages` when
something has to be installed: without it the copy shares the project's packages, and an install
there would change the project.
Done when: the copy exists.

### 3. Build the smallest thing that can answer
Follow the page for the kind: [works.md](references/works.md), [logic.md](references/logic.md) or
[look.md](references/look.md). No tests, no polish, no error handling the question does not ask
for. Made-up or seeded data; no live accounts, payments or customer data. An outside service is
called only if the question is about it and the user agreed.
Run what gives evidence with `prove_idea.py run <slug> -- <command>`, so that the output is kept.
Two different attempts that both fail are an answer too: stop there and say what blocked them.
Done when: there is a result to hold against the rule, or the attempts are used up.

### 4. Get the answer
- **works**: compare the run with the rule. A result near the limit, or on data unlike the real
  data, is unclear, not yes.
- **logic** and **look**: the user decides. Give them the page or the address, say what to try and
  what already surprised you, and stop there until they answer. Change it and show it again as
  often as they like.
Never bend the rule after seeing the result. If the rule was wrong, say so and agree a new one.
Done when: the answer is yes, no, a named choice, or unclear with what would settle it.

### 5. Close it
Stop any server you started for it, then
`prove_idea.py finish <slug> --answer yes|no|unclear --because "<the deciding fact>" --not-shown "<what this did
not test: made-up data, load, browsers, choices the user made>"`. Both go into the note, which is all
the design will see. It saves the
code on the local branch `idea/<slug>`, removes the copy, and checks the project is as it was.
Report: the answer first, then the evidence, what surprised you, what it does not show (other
data, load, browsers), and what it means for the design. Offer to save it as
`docs/findings/<slug>.md`; after a yes run `prove_idea.py note <slug>`. Next step: `brief` or
`blueprint`, which read that folder.
Done when: the answer is in the reply and the copy is gone.

## Never
- Move throwaway code into the project, or merge or push its branch. The real thing is built new,
  from the answer.
- Install packages in a copy that shares the project's.
- Answer yes from reading alone when the question was whether it works.
- Delete an `idea/` branch unasked.
