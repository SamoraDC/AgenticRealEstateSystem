"""Reads dates and times such as "terça às 14h", "tomorrow morning" or "el 5 de enero"."""

import re
from datetime import date, time, timedelta

from .language import COUNTED, Language, plain

# "A segunda opção" is the second option and "quinta avenida" is a street, not Monday and Thursday.
_ORDINAL_NOUNS = (
    r"(?!\s+(?:opc\w+|casa|cobertura|vez|visita|rua|avenida|parte|semana|mais|melhor|"
    r"d(?:a lista|elas|essas|estas))\b)"
)


def _weekday(portuguese: str, others: str) -> str:
    return rf"(?:\b(?:{portuguese}[- ]feira|{others})\b|(?<!\ba )\b{portuguese}\b(?!-){_ORDINAL_NOUNS})"


_WEEKDAYS = [
    _weekday("segunda", "monday|lunes"),
    _weekday("terca", "tuesday|martes"),
    _weekday("quarta", "wednesday|miercoles"),
    _weekday("quinta", "thursday|jueves"),
    _weekday("sexta", "friday|viernes"),
    r"\b(?:sabado|saturday)\b",
    r"\b(?:domingo|sunday)\b",
]

_MONTHS = [
    "jan|january|janeiro|ene|enero",
    "feb|february|fev|fevereiro|febrero",
    "mar|march|marco|marzo",
    "apr|april|abr|abril",
    "may|mai|maio|mayo",
    "jun|june|junho|junio",
    "jul|july|julho|julio",
    "aug|august|ago|agosto",
    "sep|sept|september|set|setembro|septiembre",
    "oct|october|out|outubro|octubre",
    "nov|november|novembro|noviembre",
    "dec|december|dez|dezembro|dic|diciembre",
]
_MONTH_NUMBER = {name: i for i, names in enumerate(_MONTHS, 1) for name in names.split("|")}
_MONTH = "|".join(_MONTH_NUMBER)
# "Check out 3 places" and "set 2 visits" are not October and September.
_MONTH_FIRST = "|".join(name for name in _MONTH_NUMBER if name not in ("out", "set", "ago"))

_HOURS_AFTER = r"\s*(?:[:h]|am\b|pm\b|d[ae] (?:la )?(?:manha|manana|tarde|noite|noche)\b)"
_DAY = re.compile(
    r"\b(?:dia\s+(\d{1,2})\b"
    rf"|(?:el|the|on the)\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!{COUNTED}))(?!{_HOURS_AFTER})"
)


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


def _next_day(today: date, day: int, weekday: int | None = None) -> date | None:
    """Return the next date with this day of the month, on this weekday if one is given."""
    for months_ahead in range(3):
        years, month = divmod(today.month - 1 + months_ahead, 12)
        found = _safe_date(today.year + years, month + 1, day)
        if found and found >= today and weekday in (None, found.weekday()):
            return found
    return None


def parse_date(message: str, today: date, language: Language = "en") -> date | None:
    """Return the day a message talks about. ``today`` is the local date of the property."""
    text = plain(message).replace("24/7", " ")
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
    if match := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th|o)?\s+(?:de |of )?({_MONTH})\b", text):
        return _next(today, _MONTH_NUMBER[match[2]], int(match[1]))
    if match := re.search(
        rf"\b({_MONTH_FIRST})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!{COUNTED}|{_HOURS_AFTER})", text
    ):
        return _next(today, _MONTH_NUMBER[match[1]], int(match[2]))
    if match := _DAY.search(text):
        return _next_day(today, int(match[1] or match[2]))
    for number, name in enumerate(_WEEKDAYS):
        if match := re.search(rf"{name}(?:,?\s+(\d{{1,2}})\b(?!{COUNTED}|{_HOURS_AFTER}))?", text):
            next_one = today + timedelta(days=(number - today.weekday() - 1) % 7 + 1)
            return (_next_day(today, int(match[1]), number) if match[1] else None) or next_one
    return None


_HOUR = re.compile(
    r"(?P<lead>\b(?:as|at|a las?|half past)\s+)?"
    r"(?<![\d/.,:$-])\b(?P<h>\d{1,2})(?:[:h](?P<m>\d{2}))?(?![\d/])"
    r"(?P<unit>\s*(?:h|hs|hrs|horas|o'?clock)\b)?"
    r"(?P<half>\s+(?:e meia|y media)\b)?"
    r"(?P<morning>\s*am\b|\s+(?:da|de la|in the)\s+(?:manha|manana|morning)\b)?"
    r"(?P<later>\s*pm\b|\s+(?:da|de la|in the|at)\s+(?:tarde|afternoon|evening|noite|noche|night)\b)?"
    rf"(?P<counted>{COUNTED})?"
)


def parse_time(message: str) -> time | None:
    """Return the time a message asks for. "At 3" means 15:00, since visits happen by day."""
    text = plain(message).replace("a.m.", "am").replace("p.m.", "pm")
    if match := re.search(r"\b(?:meio[- ]dia|noon|mediodia)\b(\s+(?:e meia|y media)\b)?", text):
        return time(12, 30 if match[1] else 0)
    for match in _HOUR.finditer(text):
        half = match["half"] or "half" in (match["lead"] or "")
        certain = match["m"] or match["unit"] or half or match["morning"] or match["later"]
        if not certain and (not match["lead"] or match["counted"]):
            continue
        hour, minute = int(match["h"]), 30 if half else int(match["m"] or 0)
        if match["morning"]:
            hour = 0 if hour == 12 else hour
        elif hour < 12 and (match["later"] or 1 <= hour <= 7):
            hour += 12
        if hour < 24 and minute < 60:
            return time(hour, minute)
    return None


def parse_period(message: str) -> tuple[time, time] | None:
    """Return the limits of "in the morning" or "in the afternoon"."""
    text = plain(message)
    if re.search(r"\b(?:de|pela|da) manha\b|\bmorning\b|\b(?:por|en|de) la manana\b", text):
        return time(0), time(12)
    if re.search(r"\btarde\b|\bafternoon\b", text):
        return time(12), time(23, 59)
    return None
