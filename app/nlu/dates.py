"""Reads dates and times such as "terça às 14h", "tomorrow morning" or "el 5 de enero"."""

import re
from datetime import date, time, timedelta

from .language import Language, plain

_WEEKDAYS = [
    r"segunda(?:-feira| feira)?|monday|lunes",
    r"terca(?:-feira| feira)?|tuesday|martes",
    r"quarta(?:-feira| feira)?|wednesday|miercoles",
    r"quinta(?:-feira| feira)?|thursday|jueves",
    r"sexta(?:-feira| feira)?|friday|viernes",
    r"sabado|saturday",
    r"domingo|sunday",
]

_MONTHS = [
    "jan|ene", "fev|feb", "mar", "abr|apr", "mai|may", "jun",
    "jul", "ago|aug", "set|sep", "out|oct", "nov", "dez|dec|dic",
]  # fmt: skip
_MONTH = "|".join(f"(?P<m{i}>(?:{names})[a-z]*)" for i, names in enumerate(_MONTHS, 1))


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _next(today: date, month: int, day: int) -> date | None:
    """Return the next time this month and day happen."""
    this_year = _safe_date(today.year, month, day)
    if this_year and this_year >= today:
        return this_year
    return _safe_date(today.year + 1, month, day)


def _month_of(match: re.Match[str]) -> int:
    return next(i for i in range(1, 13) if match[f"m{i}"])


def parse_date(message: str, today: date, language: Language = "en") -> date | None:
    """Return the day a message talks about. ``today`` is the local date of the property."""
    text = plain(message)
    if match := re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text):
        return _safe_date(*map(int, match.groups()))
    if match := re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", text):
        first, second = int(match[1]), int(match[2])
        month, day = (first, second) if language == "en" else (second, first)
        if month > 12:
            month, day = day, month
        if match[3]:
            year = int(match[3])
            return _safe_date(year if year > 99 else 2000 + year, month, day)
        return _next(today, month, day)
    if re.search(r"\b(?:depois de amanha|day after tomorrow|pasado manana)\b", text):
        return today + timedelta(days=2)
    if re.search(r"\b(?:amanha|tomorrow)\b|(?<!la )(?<!esta )\bmanana\b", text):
        return today + timedelta(days=1)
    if re.search(r"\b(?:hoje|today|hoy)\b", text):
        return today
    if match := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th|o)?\s+(?:de |of )?(?:{_MONTH})\b", text):
        return _next(today, _month_of(match), int(match[1]))
    if match := re.search(rf"\b(?:{_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", text):
        return _next(today, _month_of(match), int(match[13]))
    for number, names in enumerate(_WEEKDAYS):
        if re.search(rf"\b(?:{names})\b", text):
            return today + timedelta(days=(number - today.weekday() - 1) % 7 + 1)
    if match := re.search(
        r"\b(?:dia|el|on the|the)\s+(\d{1,2})(?:st|nd|rd|th)?\b(?!\s*[:h])", text
    ):
        day = int(match[1])
        for months_ahead in range(3):
            month = (today.month - 1 + months_ahead) % 12 + 1
            year = today.year + (today.month - 1 + months_ahead) // 12
            found = _safe_date(year, month, day)
            if found and found >= today:
                return found
    return None


def parse_time(message: str) -> time | None:
    """Return the time a message asks for. "At 3" means 15:00, since visits happen by day."""
    text = plain(message).replace("a.m.", "am").replace("p.m.", "pm")
    if re.search(r"\b(?:meio[- ]dia|noon|mediodia)\b", text):
        return time(12)
    match = (
        re.search(r"\b(?P<h>\d{1,2})(?::|h)(?P<m>\d{2})\s*(?P<half>am|pm)?\b", text)
        or re.search(r"\b(?P<h>\d{1,2})(?P<m>)\s*(?P<half>am|pm)\b", text)
        or re.search(r"\b(?P<h>\d{1,2})(?P<m>)(?P<half>)\s*(?:h|hs|hrs|horas|o'?clock)\b", text)
        or re.search(r"\b(?:as|at|a las?)\s+(?P<h>\d{1,2})(?P<m>)(?P<half>)\b(?!\s*/)", text)
    )
    if not match:
        return None
    hour, minute = int(match["h"]), int(match["m"] or 0)
    if match["half"] == "pm" and hour < 12:
        hour += 12
    elif match["half"] == "am" and hour == 12:
        hour = 0
    elif not match["half"] and 1 <= hour <= 7:
        hour += 12
    return time(hour, minute) if hour < 24 and minute < 60 else None


def parse_period(message: str) -> tuple[time, time] | None:
    """Return the limits of "in the morning" or "in the afternoon"."""
    text = plain(message)
    if re.search(r"\b(?:de|pela|da) manha\b|\bmorning\b|\b(?:por|en|de) la manana\b", text):
        return time(0), time(12)
    if re.search(r"\btarde\b|\bafternoon\b", text):
        return time(12), time(23, 59)
    return None
