> Brief for AT: the parts of architecture.md this agent needs. Read architecture.md only if this brief points to something it does not contain.

# Architecture: invoice reminders
Type: feature · Size: small

## 1. Goal
A reminder is emailed to the customer of an overdue invoice. A paid invoice is never reminded.

## 3. Stack
TypeScript on Node 22, no dependencies. Acceptance: `node --experimental-strip-types --test "acceptance/*.test.ts"`.

## 6. Contracts between modules
**`billing/reminders.ts`** (WP-01)
```ts
export type Invoice = {
  readonly number: string;
  readonly email: string;
  readonly due: string; // an ISO date, YYYY-MM-DD
  readonly paid: boolean;
};

export function remind(invoice: Invoice, today: string, mailer: Mailer): void;
```
- `Mailer` is `{ send(to: string, subject: string): void }`. `remind` calls `mailer.send` once, with `invoice.email` and the text `Invoice <number> is overdue`, when `today > invoice.due` and the invoice is not paid; otherwise it calls nothing.

## 8. Acceptance criteria
- AC-001 · An overdue invoice is reminded
  - Scenario: invoice `F-7`, email `ana@example.com`, due 2026-03-01, not paid.
  - Action: `remind(invoice, "2026-03-05", mailer)`.
  - Expected: `mailer.send` called once with `("ana@example.com", "Invoice F-7 is overdue")`.
  - Must not: send twice.
  - Check: `acceptance/reminders.test.ts, tests named AC-001`
- AC-002 · A paid invoice is never reminded
  - Scenario: the same invoice, paid.
  - Action: `remind(invoice, "2026-03-05", mailer)`.
  - Expected: `mailer.send` is not called.
  - Must not: any email for a paid invoice, overdue or not.
  - Check: `acceptance/reminders.test.ts, tests named AC-002`

## 9. Test strategy
Acceptance tests use a fake mailer that records what it is asked to send; no real email.
