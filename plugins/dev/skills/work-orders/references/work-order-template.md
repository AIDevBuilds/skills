# Work order template

One file per order, named `NN-<slug>.md`: `01` is the first, and an order always comes after its blockers. Copy everything below
the line and replace each `<...>`. `scripts/order_graph.py` reads the front matter, so keep its
keys and the `[a, b]` list form.

---

```markdown
---
id: <NN>
title: <the behaviour this order makes work, in a few words>
kind: feature            # feature | prefactor | expand | migrate | contract | integrate
status: todo             # todo | doing | done
depends_on: [<NN>, ...]  # orders that must be done first; [] when it can start now
files: [<glob>, ...]     # planned files to create or change; update it if the plan changes
acceptance: [<AT1>, ...] # the brief's acceptance test ids this order owns; [] for structural kinds
verify: <the command that proves it, e.g. pytest tests/export/test_csv.py>
brief: <docs/briefs/<slug>.md, or none>
issue: <link once published, or none>
---

# <NN>: <title>

## What it makes work
<The behaviour, end to end, as the user or caller sees it when this order lands. Not a list of
layers to touch.>

## Acceptance tests
- **AT1** (<seam>): <quoted word for word from the brief>
<For a structural order (prefactor, expand, migrate, contract): what must stay true, e.g.
"the existing test suite passes unchanged; no caller is changed".>

## Waits for
- <NN: title, and what it provides that this order needs>, or "nothing, can start now".

## Out of scope for this order
- <Behaviour that belongs to another order, with its number.>

## Notes
<Decisions from the brief or blueprint this order must follow, prior art to copy, or "none".
No line numbers or working code: they go stale before the order is picked up.>
```

## Kinds
- **feature**: a vertical slice; owns 1 to 4 acceptance tests.
- **prefactor**: reshapes existing code without changing behaviour, so later orders are simpler.
- **expand / migrate / contract / integrate**: the wide-refactor sequence in
  [wide-refactor.md](wide-refactor.md).
