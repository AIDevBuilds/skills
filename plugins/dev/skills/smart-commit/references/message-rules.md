# Message rules

Used when the repo has no rules of its own (step 4 of the skill). Based on Conventional
Commits 1.0.0.

## Shape

```
type(scope): subject

body (optional)

footers (optional)
```

## Type: pick exactly one
| Type | When |
|---|---|
| `feat` | A capability the user or caller can now use |
| `fix` | Wrong behaviour made right |
| `perf` | Same behaviour, faster or lighter |
| `refactor` | Code moved or reshaped, behaviour unchanged |
| `style` | Formatting only: whitespace, quotes, import order |
| `test` | Tests only |
| `docs` | Documentation and comments only |
| `build` | Build system, packaging, dependencies |
| `ci` | Pipeline configuration |
| `chore` | Upkeep that fits none of the above |
| `revert` | Undoes an earlier commit; body says which hash |

If two types seem to fit, the change is probably two commits (step 5).

## Scope
The area a reader would search for: a module, package, plugin or route (`auth`, `billing`,
`cli`). Reuse scopes from `git log`. Leave it out when the change spans many areas.

## Subject
- Imperative, as if finishing "This commit will ...": `add`, `fix`, `drop`, not `added`.
- 72 characters or fewer for the whole first line; no full stop at the end.
- Case: follow the repo's recent commits; lower case when there is no pattern.
- Say what changed for the reader, not which files: `fix(cart): reject zero quantities`,
  not `update cart.py`.

## Body
Add one when the change needs a why: more than one file, more than about 10 changed lines,
or a change in behaviour. A typo fix or a version bump needs only the subject.
- 1-5 lines or bullets, wrapped at 72 characters.
- Why the change was made and what it affects; not a line-by-line account of the diff.
- Mention anything a reviewer would otherwise ask: a side effect, a follow-up, a known limit.

## Footers
- `BREAKING CHANGE: <what callers must change>` when a public function, route, CLI flag,
  config key or file format is removed or renamed. Also add `!` after the type: `feat(api)!:`.
- `Refs #<n>` links an issue; `Fixes #<n>` closes it on merge. Use `Fixes` only when the user
  says the commit resolves it.

## Trailers
Add none unless the repo's rules require one (for example `Signed-off-by` for DCO) or the user
asks. Some repos forbid any mention of tools in history; when the instructions say so, follow
them.

## Never in a message
Customer or company names, people's emails, ticket contents, secrets, internal hostnames.
Describe the technical symptom instead.
