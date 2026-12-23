// Pricing helpers for the shop.

export type Line = { readonly priceCents?: number; readonly quantity: number };

const DISCOUNT_THRESHOLD_CENTS = 25000;
const DISCOUNT_FACTOR = 0.85;

/** The total after the large-basket discount. */
export function discount(totalCents: number): number {
  return totalCents > DISCOUNT_THRESHOLD_CENTS ? totalCents * DISCOUNT_FACTOR : totalCents;
}

/** The sum of price times quantity over the lines that count. */
export function basketTotal(lines: readonly Line[]): number {
  return lines
    .filter((line) => line.quantity > 0)
    .reduce((sum, line) => sum + (line.priceCents ?? 0) * line.quantity, 0);
}
