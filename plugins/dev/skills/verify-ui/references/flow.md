# The flow file

JSON, one object. Keep it in the system temp folder.

```json
{
  "base": "http://localhost:3000",
  "widths": [390, 1280],
  "steps": [
    { "name": "open the cart", "goto": "/cart",
      "expect": [{ "role": "heading", "name": "Your cart" }] },
    { "name": "open the menu", "widths": [390], "click": { "role": "button", "name": "Menu" },
      "expect": [{ "role": "link", "name": "Orders" }] },
    { "name": "enter a code", "fill": { "label": "Discount code" }, "with": "SAVE10" },
    { "name": "apply it", "click": { "role": "button", "name": "Apply" },
      "expect": [{ "text": "10% off" }, { "gone": { "text": "Total: 40.00" } }] }
  ]
}
```

## Actions: one per step
| Action | Value |
|---|---|
| `goto` | a path on `base`; the first step must be one |
| `click`, `check`, `uncheck`, `hover` | a control |
| `fill`, `select` | a control, plus `"with": "<text>"` |
| `press` | a key for whatever has the focus: `"Enter"`, `"Escape"`, `"Tab"` |

## Naming a control
Exactly one of `role` (with `name`), `label`, `text`, `placeholder`, `testid`, `css`. Prefer
`role` and `label`: they are what a visitor and a screen reader get. If only `css` finds a button,
that is worth reporting: it has no accessible name.
- `"exact": true` when "Save" also matches "Save as".
- `"in": { ... }` looks inside another control: the Remove button in one row,
  `{ "role": "button", "name": "Remove", "in": { "role": "listitem", "nth": 0 } }`.
- `"nth": 0` takes the first of several.

## Expectations: what must be true within 5 seconds
| Expectation | True when |
|---|---|
| `{ "text": "Saved" }`, or any control | it is visible |
| `{ "gone": { "text": "Mug" } }` | it is not visible |
| `{ "url": "/thanks" }` | the address has this path (add `?` or `#` to compare those too) |
| `{ "of": { "role": "listitem" }, "count": 2 }` | that many are visible |
| `{ "of": { "label": "Email" }, "value": "" }` | the field holds this text |
| `{ "of": { ... }, "state": "disabled" }` | `enabled`, `disabled`, `checked`, `unchecked`, `focused` |

`goto`, `click`, `press` and `select` need at least one. If all of a step's expectations already
held before the action, the step is reported as "proves nothing".

## Checked at every step without asking
- an uncaught error, or `console.error` (React and Next.js report bad keys and hydration here)
- a request to a local address that failed or answered 400 or above
- the page scrolling sideways, with the element that causes it
- an image that did not load
- the page leaving for an address that is not local

Failures of other hosts (fonts, analytics) are listed as "not counted".

`"ignore": ["regex"]` leaves out known noise. The report still prints each ignored line. Only for
errors the user has said to leave.

## When a step expects an error answer
A wrong password that answers 401 is a failed request and fails the step. If that answer is the
right one, list exactly it: `"ignore": ["401 POST /api/login"]`, and say so in the report.

## Result
`report.json` and one screenshot per step and width, in the folder the script prints. Exit code 0
pass, 1 the page failed or was not proven, 2 the flow or the server is wrong, 3 Playwright or a
browser is missing. What was typed into fields is not written to the report; it can be seen in
the screenshots.
