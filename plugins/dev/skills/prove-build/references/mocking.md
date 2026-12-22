# What to replace in a test, and how

Replace only what the test cannot control or should not touch: the network, a third-party
service, the clock, randomness, and sometimes the file system or an email sender. Your own
modules run for real. Replacing them makes the test check your wiring of the replacements, not
the behaviour.

## Pass dependencies in
Code that creates its own HTTP client or reads the clock directly can only be tested by patching
globals. Take them as arguments (or constructor parameters) with sensible defaults:

```ts
export async function invoiceIsOverdue(id: string, deps = { now: () => new Date(), invoices }) {
  const invoice = await deps.invoices.get(id);
  return invoice.dueDate < deps.now();
}

// test: no patching, the clock is just a value
expect(await invoiceIsOverdue("inv_1", { now: () => new Date("2027-01-10"), invoices: fakeInvoices }))
  .toBe(true);
```

## One function per outside operation
Wrap each call to the outside in a small function named for what it does (`getExchangeRate`,
`sendReceipt`), not a general `request(method, url, body)`. A test then replaces one clear
operation, and the replacement's shape is easy to keep honest.

## Fakes before mocks
A fake is a small working stand-in: an in-memory store with `get` and `save`. It behaves like the
real thing, so a test using it checks behaviour. A mock that only records calls invites tests
about calls. Use a mock when the call itself is the behaviour (an email was sent, once, to the
right address).

## Keep replacements true to the real thing
Build a replacement's responses from a real one: a response saved from the sandbox API, the
provider's documented example, the real error shape. Note where it came from next to it. When
the real service changes, the saved response is what needs updating, and a contract test against
the sandbox (run separately, not in every build) is what notices.

## Never
- Replace the module under test, or a module of your own between the seam and the behaviour.
- Assert that a replacement was called with an argument the test itself just passed in.
- Let a mock return a shape the real dependency never returns.
