# The hypothesis log

Write three to five guesses before probing anything. One guess anchors you: every result gets
read as support for it. Several, ranked, keep you honest about which one a result points to.

## A testable guess
Each guess names a cause and something a probe will show if it is right:

> **H2**: the cart total is cached per user, and the cache is not cleared when an item is
> removed. **If so**, logging the cache key and hit/miss in `get_total` shows a hit right after
> the removal.

A guess that no probe could prove wrong ("something with the cache") is not ready. Make it
specific enough that one result rules it out.

## Ranking
Most likely first: what the stack trace points at, what changed recently, what the shrunk case
makes unavoidable. Cheap probes can jump the queue when two guesses are close.

## The log
Kept in the conversation while working, and put in the pull request at the end:

| # | Hypothesis | If true, the probe shows | Probe | Result |
|---|---|---|---|---|
| H1 | the discount runs twice when the coupon is re-applied | two `[RC-7f3a] apply` lines per request | tagged log in `apply_discount` | disproved: one line |
| H2 | the cached total is not cleared on removal | a cache hit right after removal | log key and hit/miss in `get_total` | **confirmed**: hit with the old total |
| H3 | float rounding in the line sum | a total off by a fraction of a cent | sum with `Decimal` in a script | not needed |

**Cause**: one sentence that explains every observation, including why the others were wrong.
It goes in the commit message.

## Stop rule
Three hypotheses disproved, or three fixes tried and reverted: stop. Write down what is known,
what was ruled out and how, and ask. Repeated misses usually mean the problem is in the design
(shared state, an unclear owner of a value), not in a single line.
