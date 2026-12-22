# The summary for decision makers

The first page of the report, for a manager, business analyst or senior reader. It answers one
question: is this worth taking further? It covers the one candidate you recommend. It is not a
project plan; a plan with dates needs the design first.

## How to write it
- Plain words. No file, function or tool names, no "module", "seam" or "refactor". Say what the
  code does for the business: "the price calculation", not "the pricing module".
- Lead with what someone outside the team can see: a wrong amount, a delay, a failure. If there is
  only a cost to the team, say so; that is a fair reason, and an honest one.
- Use only what the code, the history or a run showed. A figure in an example was run, not
  imagined. How many customers, how much money and how often are not in the repository: put them
  under `to_confirm` with who could answer.
- No time or cost estimate. The script prints "Not estimated" and refuses durations in the
  options, the risks and the decision.
- Options start with "Do nothing", described fairly. Include the smallest fix when there is one
  (correct the bug, leave the structure). Recommend one.
- The decision is one the reader can make now, usually "agree to a design" and any business
  question that blocks it. Never ask them to approve the whole change unseen.

## The JSON, beside "candidates"

```json
"summary": {
  "candidate": "One module that prices an order",
  "headline": "The same order can cost less on the invoice than at checkout.",
  "problem": "Four parts of the system each work out an order's price on their own. One applies tax and discounts in a different order. A 55 euro guest order came to 71.28 at checkout and 65.45 on the invoice.",
  "impact": [
    {"who": "Customers", "what": "can be shown two different totals for one order"},
    {"who": "The team", "what": "has to repeat a pricing change in four places"}],
  "do_nothing": "The totals keep disagreeing, and each new pricing rule is another chance for a mismatch.",
  "options": [
    {"name": "Do nothing", "gives": "No work now.", "costs": "The mismatch stays."},
    {"name": "Correct the invoice only", "gives": "Totals agree again.", "costs": "Four copies remain and can drift again."},
    {"name": "One shared price calculation", "gives": "Totals agree, and a rule changes in one place.", "costs": "The most work of the three; every total has to be checked.", "recommended": true}],
  "risks": [
    {"risk": "A price changes by accident", "answer": "Today's totals are recorded as tests before anything moves."}],
  "decision": "Agree that the team designs the shared calculation, and say which total is the right one.",
  "to_confirm": ["Were invoices with the lower total sent to customers? (finance)"]
}
```
