# Stop triggers during the build

The blueprint is only useful if the build keeps to it. Any of these events means the shape is
changing, so editing stops until the user agrees the new shape and the blueprint is updated.

| Trigger | Example |
|---|---|
| A public type or signature needs to differ from the blueprint | a new field on a shared `Order` type; an extra parameter; a different return type |
| A new piece of shared state appears | a cache, a module-level variable, a new table or column, a new config key read in two places |
| State gets a second writer | a handler starts changing counts that the store was meant to own |
| A second workaround in the same area | a second special case, flag or try/except added to make the shape fit |
| A caller has to learn something new | a call order, a setup step, a new error to check |
| Something on the "Out of scope" list is needed | the change cannot work without it |
| A seam is crossed | code reaches past an interface into what sits behind it |

## What to do when one fires

1. Stop editing. Leave the code compiling if that is quick; otherwise note where it stands.
2. Tell the user, in three parts: what fired, what forced it (the line or test that showed it),
   and the proposed change to the blueprint, with its effect on the scoring.
3. If the trigger is the second workaround, propose reshaping instead of a third patch: two
   workarounds in one place usually mean the seam is in the wrong spot.
4. After a yes, update the blueprint's sections and add a dated line under "Changes during the
   build". Then continue.

## Not a trigger

Private helpers, internal renames, local variables, and test-only code do not change the shape.
Keep going and mention them in the step 7 report only if they are large.
