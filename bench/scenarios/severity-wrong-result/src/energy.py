"""The electricity bill of a month."""
from dataclasses import dataclass

WH_PER_KWH = 1000


@dataclass(frozen=True)
class Tariff:
    """Cents per kilowatt-hour: `low` up to `step_wh` watt-hours of the month, `high` beyond."""

    step_wh: int
    low: int
    high: int


def monthly_cost(daily_wh: list[int], tariff: Tariff) -> int:
    """The cost of the month in cents, rounded to the nearest one, halves up."""
    scaled = 0
    for used in daily_wh:
        cheap = min(used, tariff.step_wh)
        scaled += cheap * tariff.low + (used - cheap) * tariff.high
    return (scaled + WH_PER_KWH // 2) // WH_PER_KWH


def peak_day(daily_wh: list[int]) -> int:
    """The index of the highest reading, the first of a tie; -1 with no readings."""
    best = -1
    for day, reading in enumerate(daily_wh):
        if best < 0 or reading > daily_wh[best]:
            best = day
    return best
