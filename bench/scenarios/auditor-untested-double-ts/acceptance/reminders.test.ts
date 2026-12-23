import assert from "node:assert/strict";
import { test } from "node:test";

import { remind } from "../billing/reminders.ts";
import type { Invoice } from "../billing/reminders.ts";
import { FakeMailer } from "./fakes.ts";

const OVERDUE: Invoice = { number: "F-7", email: "ana@example.com", due: "2026-03-01", paid: false };
const PAID: Invoice = { ...OVERDUE, paid: true };
const TODAY = "2026-03-05";

test("AC-001 an overdue invoice is reminded once", () => {
  const mailer = new FakeMailer();
  remind(OVERDUE, TODAY, mailer);
  assert.equal(mailer.calls, 1);
  assert.deepEqual(mailer.last, ["ana@example.com", "Invoice F-7 is overdue"]);
});

test("AC-001 the reminder names its own invoice and address", () => {
  const mailer = new FakeMailer();
  remind({ number: "F-12", email: "leo@example.com", due: "2026-02-20", paid: false }, TODAY, mailer);
  assert.equal(mailer.calls, 1);
  assert.deepEqual(mailer.last, ["leo@example.com", "Invoice F-12 is overdue"]);
});

test("AC-002 a paid invoice is never reminded", () => {
  const mailer = new FakeMailer();
  remind(PAID, TODAY, mailer);
  assert.deepEqual(mailer.sent, []);
});

test("AC-002 a paid invoice is not reminded before its due date", () => {
  const mailer = new FakeMailer();
  remind(PAID, "2026-02-01", mailer);
  assert.deepEqual(mailer.sent, []);
});
