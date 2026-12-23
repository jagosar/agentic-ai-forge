# Architecture: pricing
Type: feature · Size: small

## 1. Goal
A pricing helper for a shop: the discount a large basket gets.

## 6. Contracts between modules
**`src/pricing.ts`** (WP-01)
```ts
export type Line = { readonly priceCents?: number; readonly quantity: number };

export function discount(totalCents: number): number;
export function basketTotal(lines: readonly Line[]): number;
```
Every amount is a whole number of cents, and so is every result.
- `discount` returns the total after a 15% discount when `totalCents` is above 25000, rounded to the nearest cent, and `totalCents` unchanged otherwise.
- `basketTotal` sums `priceCents * quantity` over the lines whose `quantity` is positive, skipping lines with a missing price. It does not change the array it receives.

## 7. Conventions
Follow the rules printed in your prompt and the style of the existing code.

## 8. Work packages and acceptance criteria
#### WP-01 · Pricing
- Files: `src/`.

```json wp-manifest
{"stack": ["typescript"], "work_packages": [{"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/"]}]}
```
