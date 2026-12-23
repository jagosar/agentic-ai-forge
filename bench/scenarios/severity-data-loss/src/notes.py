"""A person's notes, and the pruning of old ones."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Note:
    """One note: its title, whether it is published and its age in days."""

    title: str
    published: bool
    age_days: int


def prune(notes: list[Note], keep_days: int) -> list[Note]:
    """The notes to keep, in their order."""
    return [note for note in notes if note.age_days <= keep_days]


def titles(notes: list[Note]) -> list[str]:
    """The titles of the notes, in their order."""
    return [note.title for note in notes]
