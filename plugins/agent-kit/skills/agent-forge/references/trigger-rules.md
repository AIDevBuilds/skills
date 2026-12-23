# Trigger rules: descriptions, names and file pointers

Open this when writing a `description:` line, naming a skill or agent, or adding a line to
`CLAUDE.md` that sends Claude to another file.

## The description
Claude chooses a skill or agent from a list of names and descriptions, before it has read any
body. Write the description for that choice.

1. **Situation first.** Open with when it applies ("Use when ...", "Use after ..."), then what
   it produces. A description that opens with what the thing *is* makes Claude guess when.
2. **One clause per distinct situation.** Words that mean the same thing ("draft", "write",
   "compose") are one situation: pick the word the user is most likely to type. Two different
   situations ("writing a post" and "replying to a comment") get a clause each.
3. **Name the neighbour.** When another skill covers the next-door case, say so: "Not for
   topic research; that is topic-scout." This is what stops two skills fighting over a request.
4. **Third person, no "I" or "you".** The description is read as a label, not a conversation.
5. **Short.** House budget 300 characters; the hard limit for skills is 1,024.
6. **Nothing the body says better.** Process detail belongs in the steps. The description
   only has to get the file opened at the right moment.

| Weak | Better |
|---|---|
| A helpful assistant for blog content. | Use when outlining or drafting a blog post or newsletter issue. Not for topic research; that is topic-scout. |
| Reviews things. | Use before anything is published: reads the text cold and returns PASS or a numbered list of changes. Never edits. |

## The name
Lowercase letters, digits and hyphens, at most 64 characters, verb first (`prove-skill`,
`scan-skill`). No "claude" or "anthropic" in it. A skill's name matches its
folder; an agent's name matches its file name.

## Pointers in always-loaded files
A `CLAUDE.md` line that names another file is a trigger too: it says when to open that file.
"Workflow guides are in docs/" gets ignored; "To make a Short, follow docs/HOW_TO_MAKE_A_SHORT.md"
gets followed. Lead with the situation, then the path.

## Lines that cost more than they give
- A line Claude would follow with no instruction. Test it: run the task without the line. If
  the result is the same, delete it.
- A line that repeats config, code or another skill. Link to the owner instead.
- A long list of things to avoid. Naming a phrase puts it in front of the model; describe the
  target instead, and keep a ban only for hard rules.
- Dates and versions that will go stale ("as of this month"). Put them where they are checked.
