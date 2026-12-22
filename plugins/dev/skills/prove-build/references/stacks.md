# Running one test, and the suite, per stack

Use the project's own script when it has one (`npm test`, `make test`, `uv run pytest`): it
carries the right environment. These are the underlying commands for one test and for the
suite. Pass the one-test command to `proof_log.py red`, `green` and `undo-check`.

| Runner | One test | Suite for a folder |
|---|---|---|
| pytest | `pytest tests/test_price.py::test_members_pay_ten_percent_less -q` | `pytest tests/ -q` |
| Vitest | `npx vitest run src/cart.test.ts -t "applies the member discount"` | `npx vitest run src/cart` |
| Jest | `npx jest src/cart.test.ts -t "applies the member discount"` | `npx jest src/cart` |
| Go | `go test ./internal/price -run '^TestMemberDiscount$' -count=1` | `go test ./internal/price/... -count=1` |

Notes:
- **Vitest** without `run` starts watch mode and never exits. Always pass `run`.
- **Go** caches passing results; `-count=1` makes every run real, which the red and undo
  checks need.
- **pytest** exits 5 when nothing was collected; the script reports that as "no test ran", not as
  red. Check the path and the `::` test name.
- **Jest and Vitest** `-t` matches the full test name, including `describe` blocks, as a pattern.

## NestJS
Build a testing module with the real provider and replace only its outside dependencies:

```ts
const moduleRef = await Test.createTestingModule({
  providers: [InvoiceService, { provide: PaymentsClient, useValue: fakePayments }],
}).compile();
const service = moduleRef.get(InvoiceService);
```

For a route, create the app from the testing module and call it over HTTP with `supertest`
against `app.getHttpServer()`: that is the seam a client uses.

## Next.js
- **Route handlers** (`app/**/route.ts`) are exported functions taking a `Request`. Import `GET`
  or `POST` and call it with `new Request("http://localhost/api/invoices/1")`; assert on the
  returned `Response` status and `await res.json()`. Run these tests in the `node` environment.
- **Server actions** are exported async functions: call them directly with the arguments a form
  would send. Calls that read request data (cookies, headers) need that data supplied; keep them
  at the edge of the action so the logic beneath is testable without them.
