# Sorting commits into changelog sections

Open this in step 4. Try each rule in order; the first match wins.

## 1. Conventional prefix
| Prefix | Section |
|---|---|
| `feat` | Added |
| `fix` | Fixed |
| `perf`, `refactor` that changes behaviour | Changed |
| `revert` | Removed or Fixed, by what it undoes |
| `security`, or a fix for a vulnerability | Security |
| `docs`, `test`, `ci`, `build`, `chore`, `style` | skip, unless the user-facing docs changed (then Changed) |

A `!` after the type (`feat!:`) or a `BREAKING CHANGE:` footer marks the line breaking: prefix
it with **Breaking:** in its section and suggest a major bump.

## 2. Keyword in the subject (mark the line `[auto]`)
| Starts with or contains | Section |
|---|---|
| add, new, introduce, support | Added |
| fix, correct, resolve, repair | Fixed |
| remove, drop, delete | Removed |
| deprecate | Deprecated |
| update, change, rename, improve, rewrite, move | Changed |

## 3. Anything else
Mark it `[?]` and ask: Added, Changed, Removed, Fixed, Security, or skip.

## Writing the line
- Say what changed for the user, not what the code did: "Shorts render in half the time", not
  "refactor render loop".
- One line per change; merge commits that are one change ("add X", "fix typo in X").
- Keep the commit hash out of the line; the tag links to the history.
