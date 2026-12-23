# The outcome of a comment

One question decides most of them: **would someone who can read this language lose something if the
line were gone?**

## Remove
- It says what the next line says: `// loop over the users`, `# return the result`.
- It tells what happened to the code, which version control already does: "changed from 3 to 5",
  "new helper", "moved here from utils", "fixed the bug where …" with nothing about why the code
  must stay this way.
- It is a note from the writing: "as requested", "step 2: now we …", "this should work".
- It is code that was switched off, and the change itself switched it off. Older code: ask.
- It is decoration: a bare line of dashes, `// end if`, a heading over three lines. Named section
  headings that a long file uses all the way through are its style: keep them.
- It is a doc comment that only spells out the name and types again, and neither the linter
  settings nor the rest of the file asks for one on every function.

## Ask
- **Wrong or out of date:** the code does something else now. Propose the corrected text, or
  removal when the code says it by itself. First make sure that the comment is wrong and not the
  code: when the comment looks like the intention and the code like the slip, say that instead.
  A fact about something outside the code (an operating system, a vendor, a protocol) is checked
  there or left to the user. Never call it wrong from memory.
- **A TODO** with no owner, date or issue. Look in the code whether its condition is already met, and
  say what you found: "French rates exist since this change, and nothing uses the list".
- **Cannot tell:** it hints at a reason you cannot confirm. Quote it and ask.
- **It explains a name:** `days  // number of days until the trial ends`. Offer the rename that
  would make it unnecessary, with the number of places that use the name. Do not rename.

## Keep
- A reason: why this way, why not the obvious way, what broke last time.
- A fact from outside: a vendor's bug, a protocol, a law, a limit, a link to the source.
- A warning about what happens when someone changes it.
- What the types do not say: a unit, a range, who owns or closes it, what null means.
- Documentation of something other code or other people call, when it says more than the name.
- A TODO with an issue, an owner or a date.
- Anything marked `[TOOL]`: a program reads it. If it hides a real problem, such as a switched-off
  type error, say so in the report and leave it.

## Keep and offer a check
The comment states a rule that nothing enforces: "call `init()` first", "keep in step with
`schema.sql`", "must stay sorted". The comment stays. Name the cheapest thing that would catch a
mistake: a type that makes the wrong order impossible, an error at run time, a small test.

## Half and half
"// Increment the counter. Must happen before the flush or the last batch is lost." Only the first
sentence goes.
