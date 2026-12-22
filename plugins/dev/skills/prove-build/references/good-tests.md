# What makes a test worth keeping

A good test fails when the behaviour breaks and stays green when the code behind it is
reorganised. Everything below follows from that.

## Through the seam, not around it
Call the code the way its users do: the route, the exported function, the command. A test that
reaches into a private helper, or checks which internal function was called, breaks on every
refactor and says nothing about what the user gets.

```python
# Behaviour at the seam: survives a rewrite of how the price is computed
def test_members_pay_ten_percent_less():
    assert checkout_total(cart_of(100), member=True) == 90

# Coupled to the inside: breaks when _apply_rate is renamed, passes when the total is wrong
def test_member_rate_is_applied(mocker):
    spy = mocker.spy(pricing, "_apply_rate")
    checkout_total(cart_of(100), member=True)
    spy.assert_called_once_with(0.9)
```

## One behaviour, named as a fact
The name says what is true when it passes: `test_members_pay_ten_percent_less`, not
`test_discount_2`. One behaviour per test, so a failure names what broke. Several assertions are
fine when they describe the same behaviour (status code and body of one response).

## The expected value is written out
Write the answer as a literal: `== 90`. An expected value derived with the same formula as the code
(`== amount * (1 - MEMBER_RATE)`) repeats the code's logic, so a wrong formula passes in both
places. No run can catch this one, so the literal is the only guard. The undo check catches a
different fault: a test that passes whatever the code does.

## Five ways tests go wrong
- **Coupled to the inside**: asserts on calls, private state or the order of internal steps.
  Test what comes out of the seam instead.
- **Formula copied**: the expected value is worked out with the code's own formula or
  constants. Write the literal.
- **Passes by construction**: the assertion compares a value with itself, or never reaches the
  changed code. The undo check flags it: the test stays green with the change taken out.
- **Mock drift**: a mock returns what is convenient, not what the real dependency returns (a
  payment API mocked to succeed with a field the real one never sends). The test passes, the
  code fails in production. See [mocking.md](mocking.md).
- **All tests first**: a full set written before any code locks in a design nothing has tested
  yet, and the tests then get bent to fit. One test, then the code, then the next.

## When not to write one
Some checks cost more than they prove: a test that only re-states the configuration, or one
that needs ten mocks to reach one line. Prefer the closest check that runs for real (a script
against a local server, a type check, a recorded response) and say in the report what it does
not cover.
