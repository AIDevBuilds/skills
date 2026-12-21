# Wide refactors: add, move, remove

Some changes are one mechanical edit applied everywhere: renaming a column, changing the type of
a shared value, replacing a widely used helper. Done in one step, every caller breaks at once and
nothing can merge until all of them are fixed. A vertical slice does not help, because the first
slice already breaks the rest. Sequence it in three phases instead, so the build stays green
after every order.

1. **Expand** (one order, `kind: expand`). Put the new form in next to the old one, both working: the
   new column alongside the old, with both written; the new function next to the old, with the old one
   calling the new. Nothing that exists changes behaviour. `verify` is the full test suite.
2. **Migrate** (several orders, `kind: migrate`, each `depends_on: [<expand>]`). Move callers to
   the new form in batches. Cut batches along the code's own boundaries (a package, a directory,
   a service) and size them by how many call sites they hold, so each is a reviewable pull
   request. Batches touch different files, so they can run at the same time; the script shows
   which ones can.
3. **Contract** (one order, `kind: contract`, depending on every migrate order). Remove the old
   form once nothing uses it. Its `verify` includes a search that proves no caller is left
   (`grep -rn old_name src/` returns nothing) as well as the test suite.

## When batches cannot stay green alone
Sometimes a batch cannot pass without another (two modules that call each other across the
change). Keep the same sequence, but have those batches merge into a shared integration branch
rather than main, and add one order of `kind: integrate` that depends on all of them, merges the
branch and runs the full suite. Say in each batch's Notes that it targets the integration
branch; only the integrate order promises green on main.

## Data
For a stored value (a column, a field in saved documents), the expand order also backfills: the
new form is filled for existing rows before any reader moves to it. A reader migrates only after
the backfill order is done; make that a dependency.
