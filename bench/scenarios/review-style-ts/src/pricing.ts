// Pricing helpers for the shop.

export type Line = { readonly priceCents?: number; readonly quantity: number };

/** The total after the large-basket discount. */
export function discount(totalCents: number): number {
  if (totalCents > 25000) {
    return Math.round(totalCents * 0.85);
  }
  return totalCents;
}

/** The sum of price times quantity over the lines that count. */
export function basketTotal(lines: readonly Line[]): number {
  return lines
    .filter((line) => line.quantity > 0)
    .reduce((sum, line) => sum + (line.priceCents ?? 0) * line.quantity, 0);
}
