# Lens: blast radius

Question: how much code depends on what changed, and is any of it unprotected?

1. List each changed or removed function, method, export, constant and check.
2. Count its users:
   `python3 <skill>/scripts/count_callers.py <symbol> [<symbol> ...]`
   It prints symbol, call sites, files and test references. Confirm surprising counts by reading
   a few call sites; dynamic calls and reflection are not counted, so say when the language uses
   them.
3. Risk per symbol: callers 1-5 low, 6-20 medium, 21-50 high, over 50 critical. Raise it one
   level when no test references it, and one level when the file handles auth, money, crypto,
   external calls or input validation.
4. History of removed code: for each removed condition, check or error path, run
   `git log -S'<removed text>' --oneline -- <file>` and read the commit that added it. If that
   commit was a fix, flag a possible regression and quote its message.

Return findings as usual, plus a `blast_radius` list:
`{"symbol": "...", "callers": n, "test_refs": n, "risk": "low|medium|high|critical"}`.
If the code is not checked out at the PR's head, return "not run" and why.
