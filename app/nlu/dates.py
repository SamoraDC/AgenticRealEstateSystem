"""Reads dates and times such as "Tuesday at 2pm", "tomorrow morning" or "January 5th"."""

import re
from datetime import date, time, timedelta

from .words import COUNTED, plain

_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
# "Sun" alone is left out, because "does it get sun in the afternoon?" is not about a day.
WEEKDAY = (
    r"(?:mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|"
    r"sunday)"
)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)

_HOURS_AFTER = r"\s*(?::\d|am\b|pm\b|o'?clock|in the (?:morning|afternoon|evening))"
_NOT_A_DAY = rf"\b(?!{COUNTED}|{_HOURS_AFTER})"
_DAY_AND_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of )?({MONTH})\b")
_MONTH_AND_DAY = re.compile(rf"\b({MONTH})\.?\s+(?:the )?(\d{{1,2}})(?:st|nd|rd|th)?{_NOT_A_DAY}")
_DAY = re.compile(rf"\b(?:the\s+(\d{{1,2}})(?:st|nd|rd|th)|on the\s+(\d{{1,2}})){_NOT_A_DAY}")
_ON_WEEKDAY = re.compile(rf"\b({WEEKDAY})\b(?:,?\s+(\d{{1,2}}){_NOT_A_DAY})?")


# "No, Tuesday" and "why not Tuesday?" propose a day. "No Tuesdays" and "not Tuesday" refuse it.
_REFUSED = re.compile(
    r"(?<!why )\b(?:not|never|cannot|(?:ca|wo|do|does|is|did|would)n'?t|except|busy|unavailable|"
    rf"no(?=\s*(?:$|[,.;!]|(?:good|longer|{WEEKDAY}s?)\b)))\b"
)
_CLAUSES = re.compile(
    r"[,.;!](?:\s+|$)|(?<=\?)\s*|\b(?:but|only|instead|how about|what about|"
    r"(?:can|could) (?:you|we|it))\b"
)
_MOVED = re.compile(r"\b(?:change|move|switch|reschedule)\b.*?\bto\b")


# People dictate "at ten", "half past three" or "two in the afternoon"
_HOUR_WORDS = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
}
_WORD = "|".join(_HOUR_WORDS)
# "In two days", "in a week" and "a week from Monday"
_AHEAD = re.compile(rf"\bin (a|\d{{1,2}}|{_WORD}) (day|week)s?\b")
_WEEKS_FROM = re.compile(rf"\b(a|\d{{1,2}}|{_WORD}) weeks? from\b")
# "At one of the buildings" and "look at one tomorrow" count homes, so the words around matter.
_HOUR_IN_WORDS = re.compile(
    r"(?P<lead>\b(?:half past|after|around|before|until|(?<!look )(?<!looking )at) )"
    rf"(?P<alone>{_WORD})"
    rf"(?=\s*(?:$|[,.;:!?)]|(?:thirty|and|or|on|if|today|tomorrow|{WEEKDAY})\b))"
    rf"|\b(?P<word>{_WORD})(?=\s*(?:o'?clock|am|pm|thirty|in the (?:morning|afternoon|evening))\b)"
)
_BETWEEN_WORDS = re.compile(rf"\b(between|from) ({_WORD}) (and|to) ({_WORD})\b")


def _in_digits(message: str) -> str:
    """Return the plain message with its hours in digits: "at three thirty" becomes "at 3:30"."""
    text = plain(message).replace("a.m.", "am").replace("p.m.", "pm").replace("24/7", " ")
    text = re.sub(r"\b(?:noon|midday)\b", "12:00", text)
    text = _BETWEEN_WORDS.sub(
        lambda m: f"{m[1]} {_HOUR_WORDS[m[2]]} {m[3]} {_HOUR_WORDS[m[4]]}", text
    )
    text = _HOUR_IN_WORDS.sub(
        lambda m: (m["lead"] or "") + _HOUR_WORDS[m["alone"] or m["word"]], text
    )
    return re.sub(r"(\d) thirty\b", r"\1:30", text)


def _when(message: str) -> str:
    """Return the message without the days and hours that the customer does not want.

    "Tuesday doesn't work, can it be Wednesday?" is about Wednesday, and so is "change it from
    Tuesday to Wednesday".
    """
    text = _MOVED.sub(" ", _in_digits(message))
    if _REFUSED.search(text):
        # "Can't we do Tuesday?" is a polite way to propose Tuesday, so questions are kept.
        parts = _CLAUSES.split(text)
        text = ", ".join(p for p in parts if p.endswith("?") or not _REFUSED.search(p))
    return text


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


def _month_number(name: str) -> int:
    return _MONTHS.index(name[:3]) + 1


def _how_many(text: str) -> int:
    return 1 if text == "a" else int(_HOUR_WORDS.get(text, text))


def parse_date(message: str, today: date) -> date | None:
    """Return the day a message talks about. ``today`` is the local date of the property."""
    text = _when(message)
    if match := re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text):
        return _safe_date(*map(int, match.groups()))
    if match := re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", text):
        month, day = int(match[1]), int(match[2])
        if month > 12:  # "29/12" makes sense only with the day first
            month, day = day, month
        if match[3]:
            year = int(match[3])
            return _safe_date(year if year > 99 else 2000 + year, month, day)
        return _next(today, month, day)
    if match := _WEEKS_FROM.search(text):
        start = parse_date(text[match.end() :], today)
        return start + timedelta(weeks=_how_many(match[1])) if start else None
    if match := _AHEAD.search(text):
        return today + timedelta(days=_how_many(match[1]) * (7 if match[2] == "week" else 1))
    if "day after tomorrow" in text:
        return today + timedelta(days=2)
    if re.search(r"\btomorrow\b", text):
        return today + timedelta(days=1)
    if re.search(r"\b(?:today|tonight|this (?:morning|afternoon|evening))\b", text):
        return today
    if match := _DAY_AND_MONTH.search(text):
        return _next(today, _month_number(match[2]), int(match[1]))
    if match := _MONTH_AND_DAY.search(text):
        return _next(today, _month_number(match[1]), int(match[2]))
    if match := _DAY.search(text):
        return _next_day(today, int(match[1] or match[2]))
    if match := _ON_WEEKDAY.search(text):
        number = _WEEKDAYS.index(match[1][:3])
        if re.search(r"\bnext week\b", text):
            return today + timedelta(days=7 - today.weekday() + number)
        next_one = today + timedelta(days=(number - today.weekday() - 1) % 7 + 1)
        return (_next_day(today, int(match[2]), number) if match[2] else None) or next_one
    return None


_HOUR = re.compile(
    r"(?P<lead>\b(?:at|around|half past)\s+)?"
    r"(?<![\d/.,:$-])\b(?P<h>\d{1,2})(?::(?P<m>\d{2}))?(?![\d/]|,\d)"
    r"(?P<unit>\s*o'?clock\b|\s?ish\b)?"
    r"(?P<morning>\s*am\b|\s+in the morning\b)?"
    r"(?P<later>\s*pm\b|\s+(?:in the (?:afternoon|evening)|at night)\b)?"
    rf"(?P<counted>{COUNTED})?"
)


def _clock(match: re.Match[str]) -> time | None:
    """Turn an hour into a time. "At 3" means 15:00, since visits happen by day."""
    hour = int(match["h"])
    minute = 30 if "half" in (match["lead"] or "") else int(match["m"] or 0)
    if match["morning"]:
        hour = 0 if hour == 12 else hour
    elif hour < 12 and (match["later"] or 1 <= hour <= 7):
        hour += 12
    return time(hour, minute) if hour < 24 and minute < 60 else None


_ONE = (
    r"\d{1,2}(?::\d{2})?(?![\d/])"
    r"(?:\s*(?:am|pm|o'?clock)\b|\s+in the (?:morning|afternoon|evening)\b)?"
)
_LIMITS = [
    rf"\b(?:between|from)\s+(?P<low>{_ONE})\s*(?:and|to|until|-)\s*(?P<high>{_ONE})",
    rf"\b(?:after|from|no earlier than)\s+(?P<low>{_ONE})",
    rf"\b(?:before|until|by|no later than)\s+(?P<high>{_ONE})",
    rf"\b(?P<low>{_ONE})\s+(?:onwards?|or later)",
]
# "After 2pm" names an hour. "After 2" does too, but "after 2 or 3 days" does not.
_IS_HOUR = re.compile(r"\d\s*(?::\d|am\b|pm\b|o'?clock)|\d in the ")
_ENDS = re.compile(
    rf"\s*(?:$|[,.;!?)]|(?:on|if|works?|please|today|tomorrow|{WEEKDAY})\b)", re.MULTILINE
)


def _limits(text: str) -> tuple[str, tuple[time, time] | None]:
    """Read "after 2pm" or "from 9am to 11am", and return the text without it."""
    for pattern in _LIMITS:
        match = re.search(rf"{pattern}(?!{COUNTED})", text)
        if not match or not (_IS_HOUR.search(match[0]) or _ENDS.match(text, match.end())):
            continue
        ends = []
        for name, missing in (("low", time(0)), ("high", time(23, 59))):
            hour = _HOUR.search(match.groupdict().get(name) or "")
            ends.append(_clock(hour) if hour else missing)
        low, high = ends
        if low is not None and high is not None and low < high:
            return f"{text[: match.start()]} {text[match.end() :]}", (low, high)
    return text, None


def parse_time(message: str) -> time | None:
    """Return the hour a message asks for. "After 2pm" is a limit, not an hour."""
    text, _ = _limits(_when(message))
    for match in _HOUR.finditer(text):
        certain = match["m"] or match["unit"] or match["morning"] or match["later"]
        if not certain and (not match["lead"] or match["counted"]):
            continue
        if (found := _clock(match)) is not None:
            return found
    return None


_PARTS_OF_THE_DAY = {
    "morning": (time(0), time(12)),
    "afternoon": (time(12), time(23, 59)),
    "evening|tonight": (time(17), time(23, 59)),
}


def parse_period(message: str) -> tuple[time, time] | None:
    """Return the limits of "after 2pm", "from 9am to 11am" or "in the morning"."""
    text, limits = _limits(_when(message))
    if limits:
        return limits
    for words, period in _PARTS_OF_THE_DAY.items():
        if re.search(rf"(?<!good )\b(?:{words})\b", text):  # "good morning" is only a greeting
            return period
    return None


def parse_offer(answer: str, today: date) -> list[tuple[date, time]]:
    """Return what an answer offers, such as "Monday at 9:00 AM or 11:00 AM, or Tuesday at noon"."""
    days: list[date] = []
    hours: list[time] = []
    offers: list[tuple[date, time]] = []
    for part in re.split(r"[,;\n]|\.\s|\b(?:and|or)\b", answer):
        if day := parse_date(part, today):
            days.append(day)
        if at := parse_time(part):
            hours.append(at)
            offers += [(days[-1], at)] if days else []
    if len(set(hours)) == 1:  # "at 2:00 PM I have Monday and Tuesday"
        offers = [(day, hours[0]) for day in days]
    return list(dict.fromkeys(offers))
