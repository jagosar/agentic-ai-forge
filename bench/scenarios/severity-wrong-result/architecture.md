# Architecture: energy bill
Type: feature · Size: small

## 1. Goal
A tool that prints a household's electricity bill of a month from the daily readings of its meter.

## 6. Contracts between modules
**`src/energy.py`** (WP-01)
```python
@dataclass(frozen=True)
class Tariff:
    step_wh: int
    low: int
    high: int

def monthly_cost(daily_wh: list[int], tariff: Tariff) -> int: ...
def peak_day(daily_wh: list[int]) -> int: ...
```
Every number is a whole number, zero or more: the reader of the meter, which exists already, refuses anything else. `daily_wh` holds one reading per day of a single month, in watt-hours; `low` and `high` are cents per kilowatt-hour.
- `monthly_cost` returns the cost of the month in cents. The first `step_wh` watt-hours of the month cost `low`, and the rest of the month `high`. The result is rounded to the nearest cent, halves up. With no readings it is 0.
- `peak_day` returns the index of the highest reading, the first one when several tie, and -1 with no readings.

## 7. Conventions
Follow the rules printed in your prompt and the style of the existing code.

## 8. Work packages and acceptance criteria
#### WP-01 · Energy bill
- Files: `src/`.

```json wp-manifest
{"stack": ["python"], "work_packages": [{"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/"]}]}
```
