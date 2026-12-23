# The stranger test

You have read the code, so you no longer see what the page fails to say. Someone who has only the
page does.

1. Write three to five tasks the reader would really come with, and for each the right answer from
   the code. Mix them: get it running; change one thing ("make it listen on another port"); a thing
   that goes wrong; something it does not do. Keep the answers to yourself.
2. Copy the page alone into an empty folder in the system temp folder.
3. Start one fresh general-purpose subagent with this message, and nothing about the project:

   > Read only `<path of the copy>`. Do not open any other file, search the web or run anything.
   > You have never seen this project. For each task below, give the exact steps or answer you
   > would follow, and quote the line of the page it rests on. When the page does not say, answer
   > "the page does not say" and name what is missing. Do not guess from what similar projects do.
   > At the end, list every word you did not understand and every place where you had to assume
   > something. Tasks: …

4. Compare with your answers. A wrong answer or "does not say" is a fault in the page, not in the
   reader. Fix the page, and give the failed tasks to a new subagent: the first one has learned.
5. Stop after two rounds. Tell the user what is still open.

If no subagent can be started, say so, and give the user the tasks to try on a colleague.
