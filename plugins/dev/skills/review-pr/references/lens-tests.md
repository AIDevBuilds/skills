# Lens: tests

Question: if this change broke tomorrow, would a test say so?

1. List the behaviours the diff adds or changes (not the lines).
2. For each, find the test that would fail if it broke. Run the relevant tests when the project
   documents how and it is quick; say if you did not.
3. For each behaviour with no such test, write:
   - the regression it would catch, as one concrete sentence;
   - a criticality score 1-10 (10: money, data, security or a public contract);
   - the smallest test that would cover it (name, input, expected result).
4. Check the tests the diff adds: do they assert the outcome, or only that code ran? Would they
   pass with the change reverted? A test that passes either way is a finding.

Report gaps scoring 6 or more. Coverage percentages are not the goal; behaviour is.
