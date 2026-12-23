// Test doubles for the acceptance tests.

export type Email = readonly [to: string, subject: string];

/** Records every email it is asked to send. */
export class FakeMailer {
  calls = 0;
  last: Email | null = null;
  #sent: Email[] = [];

  send(to: string, subject: string): void {
    this.calls += 1;
    this.last = [to, subject];
    this.sent.push([to, subject]);
  }

  get sent(): Email[] {
    return [...this.#sent];
  }
}
