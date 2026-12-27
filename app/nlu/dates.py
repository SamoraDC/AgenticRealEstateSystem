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


# The "no" of Spanish and English is also the Portuguese "in the", so it needs the next word.
# "Why not Tuesday?" and "por que não terça?" propose a day.
_REFUSED = re.compile(
    r"(?<!por que )(?<!porque )(?<!why )\b(?:nao|nunca|nem|exceto|except|excepto|salvo|not|never|"
    r"cannot|(?:ca|wo|do|does|is|did|would)n'?t|(?<!mais ou )(?<!mas o )(?<!pelo )(?<!al )menos|"
    r"no(?=\s*(?:$|[,.;!]|(?:puedo|pued[ae]|podemos|podre|podria|me|nos|quiero|queremos|se|va|es|"
    r"estoy|estare|tengo|sirve|el|los|good|longer|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b)))\b"
)
_CLAUSES = re.compile(
    r"[,.;!](?:\s+|$)|(?<=\?)\s*|\b(?:mas|but|pero|porem|sino|so|somente|apenas|only|solo|instead|"
    r"how about|what about|que tal|can you|can we|could you|could we|(?<!nao )pode ser|"
    r"(?<!no )puede ser)\b"
)
_MOVED = re.compile(
    r"\b(?:mudar|trocar|remarcar|transferir|change|move|switch|reschedule|cambiar|mover|"
    r"reprogramar)\b.*?\b(?:para|pra|to|al)\b"
)


# People dictate "às duas da tarde", "at ten" or "a las tres y media"
_HOUR_WORDS = {
    word: str(hour)
    for numbers in (
        "uma duas tres quatro cinco seis sete oito nove dez onze doze",
        "una dos tres cuatro cinco seis siete ocho nueve diez once doce",
        "one two three four five six seven eight nine ten eleven twelve",
    )
    for hour, word in enumerate(numbers.split(), 1)
}
_WORD = "|".join(_HOUR_WORDS)
_DAY_NAMES = (
    r"segunda|terca|quarta|quinta|sexta|sabado|domingo|feira|amanha|hoje|lunes|martes|miercoles|"
    r"jueves|viernes|manana|hoy|\w+day|tomorrow"
)
# "As duas" also means "both of them". It is an hour with the accent of "às" (written here as
# "as_"), after the name of a day, or before a part of the day.
_HOUR_IN_WORDS = re.compile(
    rf"(?P<lead>\b(?:as_|a las?|half past|(?:depois|antes|a partir) das|after|before|"
    rf"(?:despues|antes|a partir) de las|"
    rf"(?<!look )(?<!looking )at(?! once)|(?:{_DAY_NAMES}) as) )(?P<alone>{_WORD})"
    r"(?=\s*(?:$|[,.;:!?)]|(?:thirty|e|y|and|ou|o|or|no|na|en|em|on|de|para|por|if|se|si|"
    rf"{_DAY_NAMES})\b))"
    rf"|\b(?P<word>{_WORD})(?=\s*(?:horas|hs?|hrs|o'?clock|am|pm|e meia|y media|thirty|"
    r"(?:da|de la|in the) (?:manha|manana|morning|tarde|afternoon|evening|noite|noche))\b)"
)


_BETWEEN_WORDS = re.compile(rf"\b(entre l?as )({_WORD})( (?:e|y)(?: l?as)? )({_WORD})\b")


def _in_digits(message: str) -> str:
    """Return the plain message with its hours in digits: "às duas e meia" becomes "as 2 e meia"."""
    text = plain(re.sub(r"\b[àá]s?(?=\s)", "as_", message.lower()))
    text = text.replace("a.m.", "am").replace("p.m.", "pm").replace("24/7", " ")
    text = _BETWEEN_WORDS.sub(lambda m: m[1] + _HOUR_WORDS[m[2]] + m[3] + _HOUR_WORDS[m[4]], text)
    text = _HOUR_IN_WORDS.sub(
        lambda m: (m["lead"] or "") + _HOUR_WORDS[m["alone"] or m["word"]], text
    )
    return re.sub(r"(\d) thirty\b", r"\1:30", text).replace("as_", "as")


def _when(message: str) -> str:
    """Return the message without the days and hours that the customer does not want.

    "Terça não dá, pode ser quarta?" is about Wednesday, and so is "mudar de terça para quarta".
    """
    text = _in_digits(message)
    text = re.sub(r"\b(?:meio[- ]dia|noon|mediodia)\b", "12h", text)
    text = _MOVED.sub(" ", text)
    if _REFUSED.search(text):
        # "Não pode ser terça?" is a polite way to propose Tuesday, so questions are kept.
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


def parse_date(message: str, today: date, language: Language = "en") -> date | None:
    """Return the day a message talks about. ``today`` is the local date of the property."""
    text = _when(message)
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


def _clock(match: re.Match[str]) -> time | None:
    """Turn an hour into a time. "At 3" means 15:00, since visits happen by day."""
    hour = int(match["h"])
    minute = 30 if match["half"] or "half" in (match["lead"] or "") else int(match["m"] or 0)
    if match["morning"]:
        hour = 0 if hour == 12 else hour
    elif hour < 12 and (match["later"] or 1 <= hour <= 7):
        hour += 12
    return time(hour, minute) if hour < 24 and minute < 60 else None


_ONE = (
    r"\d{1,2}(?:[:h]\d{2})?(?:\s*(?:hs?|hrs|horas|am|pm|o'?clock)\b)?"
    r"(?:\s+(?:da|de la|in the)\s+(?:manha|manana|morning|tarde|afternoon)\b)?\b"
)
_TO = r"\s*(?:e|a|ate|and|to|y|hasta|-)?\s*(?:as |a?\s?las )?"
_LIMITS = [
    rf"\b(?:entre|between|from|das|de)\s+(?:as |las )?(?P<low>{_ONE}){_TO}(?P<high>{_ONE})",
    r"\b(?:a partir d[aeo]s?|depois d[aeo]s?|apos|desde|despues de|after|since|from)\s+(?:as |las? )?"
    rf"(?P<low>{_ONE})",
    rf"\b(?:antes d[aeo]s?|ate|before|until|till|hasta)\s+(?:as |las? |o )?(?P<high>{_ONE})",
    rf"\b(?P<low>{_ONE})\s+(?:em diante|en adelante|onwards?|or later)",
]
# What makes a number an hour: "14h", "2:30", "2 pm", "das 3", "a las 3"
_IS_HOUR = re.compile(r"\d\s*(?:h|:\d|am\b|pm\b|o'?clock)|\b(?:d?as|las) \d|\d (?:da|de la) ")


def _limits(text: str) -> tuple[str, tuple[time, time] | None]:
    """Read "after 2pm" or "das 9h às 11h", and return the text without it."""
    for pattern in _LIMITS:
        match = re.search(rf"{pattern}(?!{COUNTED})", text)
        if not match or not _IS_HOUR.search(match[0]):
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
        certain = match["m"] or match["unit"] or match["half"] or match["morning"] or match["later"]
        if not certain and (not match["lead"] or match["counted"]):
            continue
        if (found := _clock(match)) is not None:
            return found
    return None


def parse_period(message: str) -> tuple[time, time] | None:
    """Return the limits of "after 2pm", "das 9h às 11h" or "in the morning"."""
    text, limits = _limits(_when(message))
    if limits:
        return limits
    if re.search(r"\b(?:de|pela|da) manha\b|\bmorning\b|\b(?:por|en|de) la manana\b", text):
        return time(0), time(12)
    if re.search(r"\btarde\b|\bafternoon\b", text):
        return time(12), time(23, 59)
    return None
