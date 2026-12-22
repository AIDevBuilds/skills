# Finding and writing candidates

## Questions to read a cluster with
- **One rule, many files.** To change one rule, how many files must be opened? Take a real commit
  from the history that touched the cluster and list what each file contributed to it.
- **Repeated knowledge.** What do several callers each do before or after the call: the same
  checks, the same order of steps, the same error handling? That work belongs behind the surface.
- **Thin pass-throughs.** Does a file only rename or forward to another? What would a caller lose
  by calling the second one directly?
- **Leaks.** Does a caller know a table name, a key format, a vendor's error code or a file
  layout that belongs to the module it calls?
- **Split for tests only.** Is there a small function with its own test, while the bugs in the
  history were in how the pieces are combined?
- **Untested joins.** Which behaviour of the cluster has no test that would notice it breaking?

## The deletion question
Imagine the module gone and its code moved into its callers. If the same work now appears in
several of them, the module earns its place; make it deeper, do not remove it. If almost nothing
appears, it was only passing calls along, and folding it in is the candidate.

## When to leave it alone
- The files change together because they are one feature's code and its data, and one more layer
  would only add a hop.
- It is thin but stable: few commits, no bugs. A thin file nobody touches costs nothing.
- There is only one implementation behind a proposed seam and no second one in sight. Do not add
  an interface for a swap that may never come.

## Strength
- **strong**: the cost shows in the history (three or more commits changed two or more of its
  files) or in the callers (three or more files import it and repeat work), and the quoted code
  shows why. `report.py` checks the numbers and lowers it when they are missing.
- **worth a look**: the code shows the problem; the history says little.
- **speculative**: a reasonable idea with neither. At most one, listed last.

## The JSON for report.py

```json
{"scope": "shop/ (orders and pricing)",
 "looked_at": ["mail/: changes together with templates, as it should"],
 "candidates": [{
   "title": "One module that prices an order",
   "strength": "strong",
   "files": ["shop/order_total.py", "shop/order_tax.py", "shop/order_discount.py"],
   "problem": "Each caller runs discount, then tax, then rounding, in that order. invoice.py:14 does tax first.",
   "proposal": "One pricing module takes an order and returns the priced lines and total; the three steps move behind it.",
   "gain": "A pricing rule changes in one file, and callers cannot get the order wrong.",
   "if_deleted": "All three files gone: the steps reappear in checkout, invoice and refunds, so the work is real and belongs in one place.",
   "adr": {"file": "docs/adr/004-pure-steps.md", "conflict": "it asks for one file per pricing step"},
   "old_tests": ["tests/test_order_tax.py"],
   "before": {"edges": [["shop/checkout.py", "shop/order_tax.py"], ["shop/invoice.py", "shop/order_tax.py"]]},
   "after": {"edges": [["shop/checkout.py", "shop/pricing.py"], ["shop/invoice.py", "shop/pricing.py"]]}}]}
```

- `files` are tracked source files, as paths from the repository root.
- `adr` and `old_tests` are left out when there are none. Leave out numbers: the script adds them.
- `before` and `after` are for the diagrams: an edge is `[caller, called]`. Use at most about ten
  modules a side, with the same names on both sides for what does not change.
- `summary` goes beside `candidates`; see [summary.md](summary.md).
- `problem` names a file and line. `gain` says what becomes easier for the next change, not that
  the code is "cleaner".
