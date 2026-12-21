# Lens: types

Question: do the new or changed types make wrong states hard to build?

For each type, class, schema or interface the diff adds or changes:
1. Write down the rules a valid value must follow (the invariants), from the code and its use.
2. Rate 1-10, with one line each:
   - **Hidden internals:** can outside code reach in and change parts it should not?
   - **Rules in the type:** are the rules carried by the type itself (constructor checks,
     narrower types, enums) or only by comments and caller discipline?
   - **Fit:** does the type match how callers use it, or do they all convert or check it first?
   - **Checked on change:** is every path that creates or changes a value validated?
3. Flag: fields that are all optional where some are always needed, a mutable collection handed
   out, a type with no behaviour that every caller validates by hand, a string or number where
   a small enum or wrapper would stop a mix-up.

Report a finding only where a score below 5 leads to a bug a caller could plausibly write.
