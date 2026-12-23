# Proving "it's faster"

A speed claim needs more than one run of each side. Machines warm up, caches fill, and a command
that crashes early looks like the winner.

## 1. Write the claim first
One sentence, before any run: what got faster, on what data, how big, on which machine. "The
monthly export of 50,000 invoices takes less time." Without the data size there is no claim.

## 2. Get both sides ready
- **Old side:** the code before the change, in its own folder: `git worktree add <temp folder>/old <base>`,
  with its dependencies installed. Remove the worktree at the end.
- **New side:** the working tree.
- Same data, same settings, same kind of build. A debug build against a release build proves nothing.
- Read what the command measures. If starting the process is most of the time, repeat the work inside it.

## 3. Run them in turns
```bash
python3 <this skill's folder>/scripts/ab_run.py run --a "<command>" --cwd-a <old folder> --b "<command>"
```
It runs each side 7 times, alternating, and ends with `FASTER`, `SLOWER`, `NO DIFFERENCE` or
`INCONCLUSIVE`. Show the user the two commands first when they write data, cost money or call a
service that is not local; those need a yes.

## 4. Seven questions before the claim stands
| Question | How to answer it |
|---|---|
| Did the work happen? | the same output on both sides, a row or byte count, a promise that is awaited, a generator that is read to its end |
| Did anything fail? | `ab_run.py` counts failed runs; for HTTP also count the responses that are not 2xx |
| Does it repeat? | the verdict, with the range and not only the median |
| Were both sides set up alike? | build mode, versions, cache state, data, pool sizes |
| What sets the limit? | one extra run with a profiler that is not counted: `node --cpu-prof`, `python3 -m cProfile`, or `top` while it runs |
| Is the number possible? | removing a step that takes 10% of the time can save at most 10% |
| Does it matter? | time the whole request or job too: a helper that is twice as fast and takes 1% of the time changes nothing a user sees |

## 5. Word it from the result
- `FASTER`: "The export takes 38% less time (median 2.1 s, was 3.4 s; 7 runs each, on this laptop)."
- `NO DIFFERENCE`: say so. The change may still be worth keeping for another reason; name it.
- `INCONCLUSIVE`, one side not set up like the other, or no check that the work happened: "not proven", with what is missing.
- Someone else's number (a blog post, a library's README): name the source and what it was measured on, and say it was not measured here.
