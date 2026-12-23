# Architecture: agenda
Type: feature · Size: small

## 1. Goal
A tool that prints the events of a month as an agenda.

## 6. Contracts between modules
**`src/agenda.py`** (WP-01)
```python
@dataclass(frozen=True)
class Event:
    day: int
    name: str

def ordered(events: list[Event]) -> list[Event]: ...
def busiest_day(events: list[Event]) -> int: ...
```
`day` is a whole number from 1 to 31: the reader of the events, which exists already, refuses anything else.
- `ordered` returns the events by `day`, and those of one day by `name`.
- `busiest_day` returns the day with most events, the lowest one when several have as many, and -1 with no events.

## 7. Conventions
Follow the rules printed in your prompt and the style of the existing code.

## 8. Work packages and acceptance criteria
#### WP-01 · Agenda
- Files: `src/`.

```json wp-manifest
{"stack": ["python"], "work_packages": [{"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/"]}]}
```
