"""Money, dates, sizes and names of things, always written in the same way."""

import json
from collections.abc import Mapping, Sequence
from datetime import date, time
from pathlib import Path

# The interface reads the same file, so a card and an agent never use different words.
_LABELS = json.loads((Path(__file__).parent / "labels.json").read_text(encoding="utf-8"))
TYPES: dict[str, str] = _LABELS["types"]
AMENITIES: dict[str, str] = _LABELS["amenities"]
UTILITIES: dict[str, str] = _LABELS["utilities"]
PETS: dict[str, str] = _LABELS["pets"]


def name(table: Mapping[str, str], code: str) -> str:
    """Return the name of a code of the data source, or the code itself when it is unknown."""
    return table.get(code, code.replace("_", " "))


_WITHOUT_ARTICLE = {"a/c", "beach_access", "ev_charging", "laundry", "parking"}


def amenity(code: str) -> str:
    """Return "a pool", "an ocean view" or "parking", as a sentence needs it."""
    written = name(AMENITIES, code)
    if code in _WITHOUT_ARTICLE:
        return written
    return f"{'an' if written[0] in 'aeiou' else 'a'} {written}"


def join(items: Sequence[str], word: str = "and") -> str:
    """Return "a, b and c"."""
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} {word} {items[-1]}"


def money(value: float) -> str:
    """Write an amount in US dollars, such as "$1,300"."""
    return f"${round(value):,}"


def area(feet: float) -> str:
    """Write a size, such as "1,164 sq ft"."""
    return f"{round(feet):,} sq ft"


def month_day(day: date) -> str:
    """Write "December 29"."""
    return f"{day:%B} {day.day}"


def long_date(day: date) -> str:
    """Write "Tuesday, December 29"."""
    return f"{day:%A}, {month_day(day)}"


def short_date(day: date) -> str:
    """Write "Tuesday (12/29)", for lists of days."""
    return f"{day:%A} ({day.month}/{day.day})"


def clock(at: time) -> str:
    """Write "2:00 PM"."""
    return f"{at:%I:%M %p}".lstrip("0")
