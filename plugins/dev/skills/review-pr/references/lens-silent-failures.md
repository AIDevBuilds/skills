# Lens: silent failures

Question: when something goes wrong in this code, will anyone find out?

List every place in the diff that catches an error, falls back to a default, retries, returns
an empty value on failure, or uses optional chaining or a null default to step around a missing
value. For each one, answer:

1. Which errors reach it? Name the concrete ones, including those the author probably did not
   intend to catch (a typo raising a name error, a timeout, a permission error).
2. Is the error logged with enough to act on (what failed, for which input)?
3. Does the caller or user learn that the result is partial or a fallback?
4. Is the catch as narrow as it can be?
5. Is the fallback value safe? An empty list that reads as "no orders" is not the same as "could
   not load orders".
6. Should the error have been passed up instead?

Severity: critical when the hidden failure produces a wrong result that looks right; important
when it only loses the information needed to debug it.
