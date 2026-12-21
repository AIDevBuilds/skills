# Fan-out for contested designs (`deep`)

One mind drafting two shapes tends to make the second a variation of the first. With `deep`,
three fresh subagents each design the change under a different constraint, without seeing each
other's work or your own draft. Their results are options for the user, not votes.

## How to run it

1. Start all three in one message, using the built-in `Plan` agent (read-only). If it is not
   available, use a general-purpose agent and tell it not to edit, write or run anything that
   changes files.
2. Give each the same packet: the one-sentence goal, the trace from step 2 (touched files and
   state owners), the path of `blueprint-template.md` in this folder for the format, and its own
   constraint below.
   Do not include your own preferred shape.
3. Ask each to return one shape in the blueprint format, its own score on the four questions, and
   the one weakness it would admit.

## The three constraints

| Agent | Constraint given |
|---|---|
| Small surface | Design the smallest public interface that can do the job: the fewest types, functions and parameters a caller ever sees. |
| Easy common case | Find the most frequent caller in the trace and make its call one obvious line; let rare cases cost more. |
| Swappable edges | Put every outside dependency (storage, network, clock, third-party API) behind an interface the core owns, so each can be replaced in tests or later. |

## Comparing the results

1. Put the three shapes side by side with the four-question scores, re-scored by you with the
   same rules so the numbers are comparable.
2. Pick the two strongest as shape A and shape B for step 4.
3. List any idea from the third shape worth grafting onto the winner (for example its error
   type or one of its seams), and say which shape it would join.
4. Show the user where the agents disagreed; disagreement marks the decisions that matter most.
