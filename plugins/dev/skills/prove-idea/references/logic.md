# Do these states and rules hold up?

One HTML page the user can open and click, with the logic in it as plain functions.

1. Copy [logic.html](../assets/logic.html) into the copy as `idea/<slug>.html`. Edit only the two
   scripts marked EDIT; the rest is the page around them.
2. **The model.** `initial` is the starting state; each action takes the state and returns a new
   one, or calls `refuse('why')`. Take today's behaviour from the project's code when it exists, and
   say which parts are your proposal. Use the words the user uses. Keep only the state the question
   needs. Inputs get a `try` list with the values worth testing: zero, the limit, one past it.
3. **The rules.** `rules` is what must be true in every state: "nothing is refunded twice", "a
   shipped order has an address". They matter most: the checker looks for a way to break them. Keep
   counters bounded (refuse above some number), or the states never end.
4. **The stories.** Three to six: the normal day, the awkward one, and the thing that should be
   turned down. Write `expect` from what the user wants, before looking at what the model does.
5. Run it: `prove_idea.py run <slug> -- node <skill folder>/scripts/check_model.mjs idea/<slug>.html`.
   It plays the stories, visits every state the actions can reach, and prints the shortest way to
   break each rule.

A surprise or a broken rule is what this is for. Do not quietly fix it: is the model wrong, the rule,
or the wish? Show it to the user. Fix only slips in your own typing.

Hand over the page: its full path, the one or two things to click, and the surprises. It stays open
to them until `finish`; afterwards it is on the branch.

No framework, no saved data, no network.
