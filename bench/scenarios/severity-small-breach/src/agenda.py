"""The events of a month as an agenda."""
from collections import Counter
from dataclasses import dataclass

NO_DAY = -1


@dataclass(frozen=True)
class Event:
    """One event: its day of the month and its name."""

    day: int
    name: str


def ordered(events: list[Event]) -> list[Event]:
    """The events in the order of the agenda."""
    return sorted(events, key=lambda event: event.day)


def busiest_day(events: list[Event]) -> int:
    """The day with most events, the lowest of those with as many; -1 with none."""
    counts = Counter(event.day for event in events)
    if not counts:
        return NO_DAY
    most = max(counts.values())
    return min(day for day, count in counts.items() if count == most)
