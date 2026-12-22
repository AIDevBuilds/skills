# Loops that show the bug

A loop is one command that fails while the bug is there and passes once it is gone. Pick the
first one on this list that can show the bug; drop down only when the one above cannot.

| # | Loop | Good for |
|---|---|---|
| 1 | **A failing test** at the seam where the bug shows | most logic bugs; becomes the regression test |
| 2 | **A script** that calls the code with the bad input and checks the output | bugs that need setup a test file makes awkward |
| 3 | **An HTTP call** (`curl` with the request that fails, compared to the expected body or status) | route, middleware and serialisation bugs |
| 4 | **A CLI run with a fixture**, output diffed against a known-good file | batch jobs, importers, generators |
| 5 | **A headless browser** step (Playwright) that clicks to the failure and checks the page | UI state, hydration, events |
| 6 | **A replay** of a captured request, message or trace | bugs seen in logs that are hard to trigger |
| 7 | **The same input through the old and the new version** | regressions: compare outputs side by side |
| 8 | **`git bisect run <loop>`** over a known-good and a known-bad commit | "it used to work" |
| 9 | **A loop run N times** (`run_n.py`) | flaky bugs; see [flaky.md](flaky.md) |
| 10 | **Steps for the user** to run, with exactly what to paste back | hardware, accounts or data you cannot reach |

## A good loop
- **Fails for this bug.** The failure shows the symptom from the report, not some other error.
- **Same result every run**, or a measured rate for a flaky bug.
- **Fast**: seconds, so it can run after every probe. Cut setup, data and steps to get there.
- **Runs without you**: no clicks, no prompts, no manual reset between runs.

## Making it sharper
- Assert on the exact wrong value, not "it raised something".
- Print the one value that matters, with a tag, instead of the whole object.
- Pin what varies: the clock, random seeds, ordering, network (a recorded response).

## When there is no loop
Say so, and say what would make one: a sample input, access to a log, a device, a redacted copy
of the data. A fix without a loop cannot be shown to work.
