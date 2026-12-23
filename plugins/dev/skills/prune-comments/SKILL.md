---
name: prune-comments
description: Use when the user asks to clean up, remove or check code comments ("remove the useless comments", "are these comments still right"), or runs /prune-comments. Works on the comments of the current change, or on named files. Not for docs pages, commit messages or renaming.
---

# Leave only the comments that tell the reader something

A comment that repeats the code costs a line and teaches people to skip comments. A wrong one costs
an afternoon. But the one line that says why the odd code is right is often the only record of it,
and some comments are switches that a linter or compiler reads. This skill removes the first kind,
finds the second, protects the rest, and proves that no code moved.

Arguments: files or folders for every comment in them; none for the comments of this change.

Script, run from inside the repository: `python3 <this skill's folder>/scripts/prune_comments.py`
(`list`, `check`).

## Steps

### 1. List
Run `prune_comments.py list`, with the files if the user named any. It shows each comment with its
lines, and keeps a copy of the files. Remember the snapshot id. `older` marks a comment the change
did not write but may have made wrong.
Done when: you have the list, or it is empty and you said so.

### 2. Sort
Read the code around each comment, then give it one of the four outcomes in
[outcomes.md](references/outcomes.md): **remove**, **ask**, **keep**, or **keep and offer a check**.
Read the code before calling a comment wrong or right. `[TOOL]` is always keep. `[code?]` looks like
switched-off code; `[doc]` is documentation for callers.
With more than about sixty comments, go file by file and read each file whole. If you stop early,
name the files you did not read.
Done when: every comment in the list has an outcome and a reason.

### 3. Remove the clear ones
Edit only comments of the outcome **remove**. A comment that is half useful loses only its useless
half. Correct nothing yet: a wrong comment waits for the user's answer, also when you are sure.
Change no code, not even spacing or a name.
Done when: they are gone and nothing else was touched.

### 4. Prove it
Run `prune_comments.py check <id>`. When it says WRONG, put the code or the tool comment back and
run it again. Once it says proven, the tests have nothing new to tell; run the linter only when you
removed a `[doc]` comment.
Done when: the script says proven.

### 5. Report and ask
Short, in this order:
1. What was removed: the count, and one example per reason.
2. What needs an answer: each **ask** with `file:line`, what is wrong or doubtful, and the text you
   propose. End with one question that covers them all.
3. Rules that nothing enforces: the comment stays; name the test, type or runtime check that would
   enforce it. Build it only if the user asks.
4. Kept comments that a reader may wonder about, each with its reason in a few words.
After the answer, make those edits and run `check <id>` again, with the same id.
Done when: every comment that was not removed or plainly fine is named.

## Never
- Remove a comment because you do not understand it. That is an **ask**.
- Rewrite a comment to something you have not confirmed in the code.
- Add new comments, unless the user agreed to the text.
- Leave the scope: an old comment elsewhere is at most a sentence in the report.
