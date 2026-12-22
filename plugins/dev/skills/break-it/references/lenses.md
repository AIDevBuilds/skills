# Lenses

Each adversary gets one. The questions are where to look first, not a checklist to fill in;
anything that breaks the intent counts, whichever lens finds it.

## inputs: values at and past the edges
- Empty: `""`, `[]`, `{}`, `None`/`null`/`undefined`, a file with no lines, a header with no rows.
- Size: one item, very many items, a very long string, `0`, `-1`, the largest int, `NaN`, `inf`.
- Shape: a missing key, an extra key, the wrong type (`"5"` for `5`), nested where flat was assumed.
- Text: unicode and emoji, combining marks, right-to-left text, whitespace only, a leading or
  trailing space, mixed line endings, a BOM, quotes and commas inside a quoted CSV field.
- Time: midnight, the end of a month, 29 February, a daylight-saving change, two time zones, a
  timestamp in seconds where milliseconds were expected.
- Order and repeats: the same item twice, items out of order, the same request sent twice.

## callers: what existing code assumes
- Find every caller of each changed function, class, route or event (`grep -rn`, the language's
  own "find references"). Run the ones that pass values the change now treats differently.
- A changed return type, an extra or missing field, `None` where a value was always returned, an
  exception where there was none, a new required argument, a renamed key.
- Defaults that moved, a sort order that changed, a side effect that was dropped (a log, a cache
  write, an event) that something downstream waits for.
- Tests or fixtures elsewhere that encode the old behaviour and now pass for the wrong reason.

## failures: when something it depends on goes wrong
- The dependency raises, times out, returns an error status, returns half the data, or is slow.
  Stub it locally to do each; never call the real service.
- Partial work: the process stops halfway through a loop of writes; is the state left consistent,
  and does a rerun fix or double it?
- Retries: a retried call that is not safe to repeat (a charge, an insert, an email).
- Concurrency: two calls at once on the same record, a read between two writes, a lock not
  released on error. Run them for real (threads, two processes) and count failures over N runs.
- Resources: a file or connection not closed on the error path, an unbounded queue or cache.
- Errors swallowed: an `except`/`catch` that hides a failure and carries on with a bad value.

## security: only when the change touches it
- Injection: input that reaches SQL, a shell, a file path, a template, a regex or `eval` without
  being escaped or bound. Build the input and show the query, path or command that results.
- Access: an action a user without the right role or owner can now perform; an ID from the request
  trusted without a check against the session.
- Secrets and data: a token, password or personal field in a log, an error message or a response.
- Parsing untrusted data: `pickle`, unsafe YAML, XML entities, zip paths with `..`.
- Run everything against local code and local stubs. Never against a real host or account.
