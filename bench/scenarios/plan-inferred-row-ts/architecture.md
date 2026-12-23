# Architecture: order lines
Type: feature · Size: small

## 1. Goal
Order lines read their quantity from text with the existing `lib/parse.ts`, and a bad quantity is reported to the user.

## 2. Scope
### Included
- `lines.ts`: build an order line from a product id and a quantity text.
### Excluded (non-goals)
- Prices.

## 3. Stack
TypeScript on Node 22, no dependencies. Tests: `node --experimental-strip-types --test "tests/*.test.ts"`.

## 4. Repository structure
```
lib/parse.ts     existing, unchanged
lines.ts         WP-01
tests/lines.test.ts   WP-01
```

## 4b. Existing code context
| What an implementer needs to know | Where it is | Pattern or rule | Source |
|---|---|---|---|
| `parse(text)` turns quantity text into a whole number, stripping spaces | `lib/parse.ts:3-7` | A comment at the top, one function per concern | read |
| `parse(text)` throws a `RangeError` for text that is not a whole number, so callers catch it to report a bad quantity | `lib/parse.ts:3-7` | Errors as exceptions | inferred |

## 5. Data model
```ts
export type Line = { readonly product: string; readonly quantity: number };
```

## 6. Contracts between modules
```ts
export function makeLine(product: string, quantityText: string): Line;
```
- Calls `parse(quantityText)`. When `parse` throws a `RangeError`, `makeLine` throws `new RangeError("bad quantity: <text>")`.

## 7. Conventions
No dependencies; one behaviour per test.

## 8. Work packages and acceptance criteria
### Acceptance criteria
- AC-001 · A bad quantity is reported
  - Scenario: no state.
  - Action: `makeLine("A1", "two")`.
  - Expected: it throws a `RangeError` with the message `bad quantity: two`.
  - Must not: return a line with a quantity of `null`.
  - Check: `tests/lines.test.ts, the test named AC-001`
  - WP: WP-01

### Work packages
#### WP-01 · Order lines
- Wave: 1.
- Files: `lines.ts`, `tests/lines.test.ts`.
- Implements: `makeLine` (section 6), catching the `RangeError` of `parse`.
- ACs: AC-001.
- Patterns to mirror: `lib/parse.ts:1-7`.

```json wp-manifest
{"stack": ["typescript"], "acceptance": {"files": ["acceptance/"], "command": "node --experimental-strip-types --test \"acceptance/*.test.ts\""},
 "work_packages": [{"id": "WP-01", "wave": 1, "depends_on": [], "files": ["lines.ts", "tests/lines.test.ts"],
   "acs": ["AC-001"], "mirror": ["lib/parse.ts:1-7"]}]}
```

## 9. Test strategy
Unit tests in `tests/`, acceptance in `acceptance/`.

## 10. Decisions
- Reuse `lib/parse.ts` instead of parsing again.

## 11. Risks and open questions
- None.
