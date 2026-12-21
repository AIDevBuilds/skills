# Blueprint

The blueprint is the agreed design of one change. It is written to `docs/blueprints/<slug>.md` once
the user agrees (step 5) and kept up to date during the build. `<slug>` is a short kebab-case
name for the change, such as `order-rate-limit`.

## Template

````markdown
# <Change name>

Status: agreed | building | built
Date: <YYYY-MM-DD>
Brief: <brief or work order path, issue link, or "none">

## Goal
<One sentence a reviewer could test.>

## Systems touched
- `<path>`: <what changes there and why>

## State and owners
| State | Owner (only writer) | Readers |
|---|---|---|
| <for example: request counts per client> | `<module>` | `<modules>` |

## Public types and signatures
```<language>
<types, interfaces and function signatures exactly as they will be written>
```

## Seams
- <Seam name>: <what sits behind it, and what may change behind it without callers noticing>

## Error modes
- <What can fail, how it is reported, and who handles it>

## What callers must know
- <Each fact a caller needs; fewer is better>

## Out of scope
- <What this change will not do>

## Decided
Picked: <shape> because <reason>.
Rejected: <the other shape, in two or three lines> because <reason>.

## Changes during the build
- <YYYY-MM-DD>: <what changed in the shape, what forced it, agreed by the user>
````

## Scoring

Score both shapes on the same four questions and show the result as a table.

| Question | How to answer it |
|---|---|
| One owner per piece of state | For each piece of state, count the modules that can change it. Every count should be 1. |
| One way to do each task | List the tasks a caller performs. Any task with two routes (two functions, a flag that switches behaviour) is a cost. |
| What callers must know | Count the facts from "What callers must know". Ordering rules, required setup calls and error codes to inspect all count. |
| Call sites that change | From the trace in step 2, how many existing call sites must be edited. Fewer is better, but not at the cost of the first three. |

When the shapes tie, prefer the one that is easier to undo.

## Example (generic)

Goal: limit each API client to 100 requests a minute.

- Shape A, middleware: one `rateLimit(store, policy)` middleware mounted before the routes; the
  store owns the counts; handlers know nothing. Call sites changed: 1 (the app setup).
- Shape B, per-route decorator: `@limit(n)` on each handler; each decorated route keeps its own
  counter. Call sites changed: every limited route; counts have several owners.

A scores better on owners and caller knowledge; B wins only if limits differ per route, which
A can also cover with a policy table.
