# Architecture: notes
Type: feature · Size: small

## 1. Goal
A tool that keeps a person's notes and tidies the old drafts away.

## 6. Contracts between modules
**`src/notes.py`** (WP-01)
```python
@dataclass(frozen=True)
class Note:
    title: str
    published: bool
    age_days: int

def prune(notes: list[Note], keep_days: int) -> list[Note]: ...
def titles(notes: list[Note]) -> list[str]: ...
```
`age_days` and `keep_days` are whole numbers, zero or more: the reader of the notes, which exists already, refuses anything else.
- `prune` returns the notes to keep, in their order. A draft (a note that is not published) older than `keep_days` is left out. A published note is always kept, whatever its age.
- `titles` returns the titles of the notes, in their order.

## 7. Conventions
Follow the rules printed in your prompt and the style of the existing code.

## 8. Work packages and acceptance criteria
#### WP-01 · Notes
- Files: `src/`.

```json wp-manifest
{"stack": ["python"], "work_packages": [{"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/"]}]}
```
