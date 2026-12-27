"""Money, dates and names of things in Portuguese, English and Spanish."""

import json
from collections.abc import Sequence
from datetime import date, time
from pathlib import Path

from app.nlu import Language

Text = dict[Language, str]

_WEEKDAYS: dict[Language, str] = {
    "en": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
    "pt": "segunda-feira terça-feira quarta-feira quinta-feira sexta-feira sábado domingo",
    "es": "lunes martes miércoles jueves viernes sábado domingo",
}
_MONTHS: dict[Language, str] = {
    "en": "January February March April May June July August September October November December",
    "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro",
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
}

# The interface reads the same file, so a card and an agent never use different words.
_LABELS = json.loads((Path(__file__).parent / "labels.json").read_text(encoding="utf-8"))
TYPES: dict[str, Text] = _LABELS["types"]
AMENITIES: dict[str, Text] = _LABELS["amenities"]
UTILITIES: dict[str, Text] = _LABELS["utilities"]
PETS: dict[str, Text] = _LABELS["pets"]

_AND: Text = {"en": "and", "pt": "e", "es": "y"}


def name(table: dict[str, Text], key: str, language: Language) -> str:
    """Translate a code of the data source, or return it readable when it is unknown."""
    return table[key][language] if key in table else key.replace("_", " ")


def join(items: Sequence[str], language: Language) -> str:
    """Return "a, b and c" in the given language."""
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} {_AND[language]} {items[-1]}"


def number(value: float, language: Language) -> str:
    """Write 1164 as "1,164" or "1.164"."""
    text = f"{value:,.0f}" if float(value).is_integer() else f"{value:,.1f}"
    if language == "en":
        return text
    return text.translate(str.maketrans(",.", ".,"))


def money(value: float, language: Language) -> str:
    """Write an amount in US dollars."""
    amount = number(round(value), language)
    return f"${amount}" if language == "en" else f"US$ {amount}"


SQUARE_METRES_IN_A_FOOT = 0.092903


def area(feet: float, language: Language) -> str:
    """Write a size in the unit that people of each language use."""
    if language == "en":
        return f"{number(round(feet), language)} sq ft"
    return f"{number(round(feet * SQUARE_METRES_IN_A_FOOT), language)} m²"


def day_name(day: date, language: Language) -> str:
    """Return the day of the week."""
    return _WEEKDAYS[language].split()[day.weekday()]


def month_day(day: date, language: Language) -> str:
    """Write "December 29" in the given language."""
    month = _MONTHS[language].split()[day.month - 1]
    return f"{month} {day.day}" if language == "en" else f"{day.day} de {month}"


def long_date(day: date, language: Language) -> str:
    """Write "Tuesday, December 29" in the given language."""
    separator = " " if language == "es" else ", "
    return f"{day_name(day, language)}{separator}{month_day(day, language)}"


def short_date(day: date, language: Language) -> str:
    """Write "Tuesday (12/29)", for lists of days."""
    numbers = f"{day.month}/{day.day}" if language == "en" else f"{day:%d/%m}"
    return f"{day_name(day, language)} ({numbers})"


def clock(at: time, language: Language) -> str:
    """Write a time as people of each language do."""
    if language == "en":
        return f"{at:%I:%M %p}".lstrip("0")
    return f"{at:%H:%M}"
