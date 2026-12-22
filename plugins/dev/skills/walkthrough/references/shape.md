# The shape of an explanation

The reader is a capable developer who is new to this area. Write what happens, naming who does it:
"`session.apply` loads the user", not "the user is loaded". Leave out what any developer knows
about the language or framework.

## In the chat
1. **The answer**, two or three sentences someone could repeat to a colleague.
2. **How it works**: numbered steps from entry to end, each with `path:line`.
3. **Watch out for**: what a reader would guess wrong, most costly first, each with `path:line`.
   Docs that disagree with the code belong here. At most five; leave out style and tidiness.
4. **Not settled by the code**: open points and who or what could settle them. Leave out if empty.

## "Where should this live?"
1. The file to create or change, in the first sentence.
2. The existing thing to copy, with `path:line`, and what differs.
3. Every place that must know about it (registration, route, config), each with `path:line`, and
   what fails if one is forgotten.
4. The tempting wrong place, if there is one, and why not.
Give no finished code unless asked.

## The JSON for `render`
```json
{"title": "How signing in works",
 "answer": "Two or three sentences.",
 "parts": [{"name": "Guard", "what": "Rejects requests with no user", "at": "app/guard.py:9", "symbol": "require"}],
 "steps": [{"from": "Client", "to": "App", "does": "Sends the request with its token",
            "at": "app/main.py:11", "symbol": "handle"}],
 "gotchas": [{"text": "A signed-out token works for up to a minute", "at": "app/revoked.py:6", "symbol": "REFRESH"}],
 "unknown": ["Whether the key is set in production"]}
```
- `title`, `answer` and `steps` are needed; `parts`, `gotchas` and `unknown` are optional.
- `from` and `to` are short part names (20 letters or fewer, at most eight in all). They become the
  columns of the diagram, so spell each one the same way every time. A step inside one part has the
  same name in both.
- `symbol` is text on the cited line, best the function's name: that is how a trace finds it.
- Write about four to twelve steps. More usually means two questions: explain the main one, name
  the other.
