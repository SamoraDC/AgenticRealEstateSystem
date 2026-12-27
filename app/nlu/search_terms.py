"""Reads search filters from a sentence such as "2 bedrooms in Brickell up to 3k"."""

import re
from typing import Any

from app.data.locations import CATALOG_AREAS, NEIGHBORHOODS

from .dates import MONTH
from .words import plain

_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}

# "2,500" or "2500.50". The size is limited, because a wall of digits is not an amount.
_DIGITS = r"\d{1,3}(?:,\d{3}){1,2}(?!\d|,\d{3})|\d{1,7}(?:\.\d{1,2})?(?!\d)"
_MONEY = rf"(?P<cur>(?:us)?\$|usd)?\s*(?P<num>{_DIGITS})\s*(?P<mult>(?:k|thousand|grand)\b)?"
# In "3,500/mo" the number is a rent. In "12/29" it is a date.
_NOT_MONEY = (
    r"(?!\s*(?:\+|bed|bdrm|bath|br\b|bd\b|ba\b|sq|m2|met(?:er|re)|feet|ft\b|\d|:|/(?!\s*mo)))"
)

_UNDER = r"(?:under|below|(?:less|fewer|smaller) than)"
_OVER = r"(?:over|above|(?:more|bigger|larger) than)"
_AT_MOST = rf"(?:{_UNDER}|up to|at most|max(?:imum)?(?: of)?|(?:(?:my|our) )?budget(?: (?:is|of))*)"
_AT_LEAST = rf"(?:{_OVER}|at least|min(?:imum)?(?: of)?|starting (?:at|from))"
# "No more than 3k" and "I can't go over 3k" are a maximum, although "more than" is a minimum. In
# "I don't mind paying more than 3k" another word changes everything, so the list is closed.
_NOT_OVER = re.compile(
    r"\b(?:no|not|nothing|never|cannot|(?:ca|do|wo|would)n'?t) "
    r"(?:(?:want|need|afford|to|pay|spend|go|show|me|anything|something|that|is|costs?) )*"
    r"(?:over|above|(?:more|higher|bigger|larger) than)\b"
)
_NOT_UNDER = re.compile(r"\b(?:no|not|nothing) (?:less|fewer|smaller) than\b")

# The limit may come after the number. In "2 bedrooms max 3000" it belongs to the next one.
_ITS_OWN = r"\b(?!\s*(?:than|of)?\s*[\d$])"
_OR_MORE = rf"\s*\b(?:or (?:more|bigger|larger)|and up|min(?:imum)?|at (?:least|minimum)){_ITS_OWN}"
_OR_LESS = rf"\s*\b(?:or (?:less|fewer|smaller)|max(?:imum)?|at most|tops){_ITS_OWN}"
_BEFORE = rf"(?:\b(?:(?P<least>{_AT_LEAST})|(?P<most>{_AT_MOST}))\s*(?:an?\s+)?)?"
_AFTER = rf"(?:(?P<or_more>{_OR_MORE})|(?P<or_less>{_OR_LESS}))?"

_ROOM = r"(?:bed(?:room)?s?|bdrms?|br|bd)\b"
_BATH = r"(?:bath(?:room)?s?|ba)\b"
_NUMBER = rf"\d{{1,2}}(?:\.5)?|{'|'.join(_NUMBERS)}"
_COUNT = rf"(?P<count>{_NUMBER})[\s-]*(?P<more>\+|or more)?"
_RANGE = rf"\b({_NUMBER})\s*(?:-|or|to|and)\s*({_NUMBER})[\s-]*"

_TYPES = [
    (r"studios?", "Studio"),
    (r"penthouses?", "Penthouse"),
    (r"lofts?", "Loft"),
    (r"town ?houses?", "Townhouse"),
    (r"condos?|condominiums?", "Condo"),
    (r"houses?", "House"),
    (r"apartments?|apts?|flats?", "Apartment"),
]

# "Apartment or house" leaves the type open. "Studio apartment" does not.
_KIND = rf"(?:{'|'.join(words for words, _ in _TYPES)})"
_EITHER = rf"\b{_KIND}\s+(?:or|and)\s+(?:an?\s+)?{_KIND}\b"
# A studio has no separate bedroom, so "a studio or 1 bedroom" is up to one bedroom
_ONE_ROOM = rf"(?:1|one)[\s-]*{_ROOM}"
_SMALL = rf"\b(?:studios?\s+or\s+(?:an?\s+)?{_ONE_ROOM}|{_ONE_ROOM}\s+or\s+(?:an?\s+)?studios?\b)"

AMENITY_WORDS = [
    (r"(?:swimming )?pools?", "pool"),
    (r"gym|fitness (?:center|room)", "gym"),
    (r"garages?|parking(?: (?:space|spot)s?)?", "parking"),
    (r"(?:ocean|sea) ?views?|views? of the (?:ocean|sea)|ocean ?front", "ocean_view"),
    (r"laundry(?: room)?|washers?|dryers?|w/d", "laundry"),
    (r"doorman", "doorman"),
    (r"(?<!pet )spa", "spa"),
    (r"pet spa", "pet_spa"),
    (r"a/c|ac|air[- ]condition\w*", "a/c"),
    (r"beach ?front|beach access|access to the beach", "beach_access"),
    (r"concierge", "concierge"),
    (r"valet", "valet"),
    (r"playground", "children_playground"),
    (r"roof ?top", "rooftop"),
    (r"smart home", "smart_home"),
    (r"storage(?: (?:unit|room|space))?", "storage_unit"),
    (r"wine cellar", "wine_cellar"),
    (r"co-?working|business center", "business_center"),
    (r"(?:private|boat) dock|pier", "private_dock"),
    (r"bbq(?: area)?|barbecue(?: area)?", "bbq_area"),
    (r"tennis(?: court)?", "tennis_court"),
    (r"(?:ev|(?:electric )?car) charg\w*", "ev_charging"),
]

_SIZE = (
    rf"\b(?P<size>{_DIGITS})\s*(?:(?P<meters>m2|sqm|square met(?:er|re)s?)|sq|square f)"
    r"\w*(?:\s+(?:ft|feet)\b)?"
)
_FEET_IN_A_METER = 10.7639

# "I don't need parking" and "without a gym" name things the customer does not ask for. "Remove the
# pool" and "anything but a studio" refuse only what comes next.
_DENIED = re.compile(
    r"(?:\b(?:not|without|except|besides|(?:do|does|did|is|was)n'?t(?: want)?)\b"
    r"(?:(?!\b(?:but|with|want)\b)[^,.;])*"
    r"|\b(?:no|(?:any|every)(?:where|thing) but|(?:remove|drop|forget|skip)(?: [^,.;]* and)?) "
    r"(?:the |an? )?)$"
)

# "I make 8,000" and "I pay 3,000 today" are not the rent that the customer is looking for.
_NOT_A_BUDGET = re.compile(
    r"\b(?:earn|income|salary|(?:i|we) (?:now |currently )?(?:make|pay)|paying)\b[^,.;]*$"
)

_DOGS = r"dogs?|pets?"
_CATS = r"cats?"

_AREAS = {plain(area): area for area in CATALOG_AREAS}
_AREAS |= {plain(city): city for city, _ in CATALOG_AREAS.values()}
_AREAS["downtown"] = "Downtown Miami"
_AREA_NAMES = sorted(_AREAS, key=len, reverse=True)
_AREA = rf"(?:{'|'.join(_AREA_NAMES)})"
_WIDE = r"greater miami|miami area|south florida"


def _its_city(name: str) -> str:
    city = plain(CATALOG_AREAS[_AREAS[name]][0])
    return rf"(?<=\b{name}),? (?:in )?(?:{city}|miami)\b(?! beach| shores)"


# "Brickell, Miami" and "South Beach in Miami" name a neighborhood and say where it is
_ITS_CITY = re.compile(
    "|".join(_its_city(n) for n, area in _AREAS.items() if area in NEIGHBORHOODS)
)


def _text(message: str) -> str:
    """Return the plain message, with "no more than" and "w/" in words that mean the same."""
    text = _NOT_UNDER.sub("at least", _NOT_OVER.sub("up to", plain(message)))
    text = re.sub(r"\bw/(?!d\b)\s*", "with ", text)  # "w/d" is a washer and a dryer
    return _ITS_CITY.sub("", text)


def _value(digits: str, multiplier: str | None) -> float:
    value = float(digits.replace(",", ""))
    return value * 1000 if multiplier else value


# "in Austin, TX": a capitalised name after a preposition, in a place this file does not know.
_ELSEWHERE = re.compile(r"\b(?:in|near)\s+((?:[A-Z][\w.'-]*\s?){1,3}(?:,\s*[A-Z]{2}\b)?)")
_NOT_A_PLACE = re.compile(
    rf"(?:{MONTH}|(?:mon|tues|wednes|thurs|fri|satur|sun)day|us|usd|i|i'[dm])\b"
)


def _asked(text: str, words: str) -> bool:
    """Tell whether the message asks for one of the words, and does not reject it."""
    found = re.finditer(rf"\b(?:{words})\b", text)
    return any(not _DENIED.search(text[: match.start()]) for match in found)


def _amount(match: re.Match[str], *, alone: bool = False) -> int | None:
    value = _value(match["num"], match["mult"])
    if match["cur"] or match["mult"]:
        return round(value)
    # Without a sign, a small number counts something and 2027 is a year. Without any word before
    # it, 33131 is a zip code.
    if value < 300 or re.fullmatch(r"20[2-4]\d", match["num"]):
        return None
    return None if alone and re.fullmatch(r"\d{5}", match["num"]) else round(value)


_SECOND = re.sub(r"\?P<(\w+)>", r"?P<\g<1>2>", _MONEY + _NOT_MONEY)
_TWO_RENTS = re.compile(
    rf"(?P<open>\b(?:between|from)\s+|(?<![\w.,#-])){_MONEY}\s*(?P<joint>and|to|-)\s*{_SECOND}"
)


def _rent_range(text: str) -> tuple[dict[str, int], str]:
    """Read "between 2k and 3k" or "$2,000-$3,000", and return the text without it."""
    for two in _TWO_RENTS.finditer(text):
        # In "between 2 and 3 thousand" the multiplier belongs to both numbers.
        low = _value(two["num"], two["mult"] or (two["mult2"] if len(two["num"]) < 3 else None))
        high = _value(two["num2"], two["mult2"])
        if not any(two[name] for name in ("cur", "cur2", "mult", "mult2")):
            # "2026 to 2027" are years and "33131-33139" are zip codes
            others = all(re.fullmatch(r"20[2-4]\d|\d{5}", two[name]) for name in ("num", "num2"))
            if others or (low < 1000 and not two["open"]):
                continue
        if two["joint"] == "and" and not (two["open"] or two["cur"]):
            continue
        if 300 <= low <= high:
            rest = f"{text[: two.start()]} {text[two.end() :]}"
            return {"min_price": round(low), "max_price": round(high)}, rest
    return {}, text


def _price(text: str) -> dict[str, int]:
    found, _ = _rent_range(text)
    if found:
        return found
    money = _MONEY + _NOT_MONEY
    for prefix, name in ((_AT_LEAST, "min_price"), (_AT_MOST, "max_price")):
        match = re.search(rf"\b{prefix}\s*{money}", text)
        if match and (value := _amount(match)) is not None:
            found[name] = value
    if not found:
        for match in re.finditer(rf"(?<![\w.,#]){money}", text):
            value = _amount(match, alone=True)
            if value is not None and not _NOT_A_BUDGET.search(text[: match.start()]):
                more = re.match(_OR_MORE, text[match.end() :])
                return {"min_price" if more else "max_price": value}
    return found


def _number(text: str) -> float:
    value = _NUMBERS.get(text) or float(text)
    return int(value) if value == int(value) else value


def _limits(match: re.Match[str], value: float) -> tuple[float | None, float | None]:
    """Return a number as a minimum, as a maximum, or as both when it has no limit around it."""
    if match["most"] or match["or_less"]:
        return None, value
    return value, None if match["least"] or match["or_more"] else value


def _count(text: str, unit: str) -> tuple[float | None, float | None]:
    """Return the limits of "2 bedrooms", "3+ bedrooms", "2 or 3 bedrooms" or "up to 2"."""
    if between := re.search(rf"{_RANGE}{unit}", text):
        low, high = sorted((_number(between[1]), _number(between[2])))
        return low, high
    match = re.search(rf"{_BEFORE}\b{_COUNT}\s*{unit}{_AFTER}", text)
    if not match:
        return None, None
    value = _number(match["count"])
    if re.match(_OVER, match["least"] or ""):  # "more than 2 bedrooms" starts at 3
        value += 1
    elif re.match(_UNDER, match["most"] or ""):
        value -= 1
    return (value, None) if match["more"] else _limits(match, value)


def _size(text: str) -> dict[str, int]:
    """Return the size limits in square feet. A size without a limit is a question, not a filter."""
    for match in re.finditer(f"{_BEFORE}{_SIZE}{_AFTER}", text):
        feet = _value(match["size"], None) * (_FEET_IN_A_METER if match["meters"] else 1)
        low, high = _limits(match, int(feet))
        if low is None or high is None:
            return {f"{'min' if high is None else 'max'}_square_footage": int(feet)}
    return {}


def _places(text: str) -> str | None:
    if wide := re.search(rf"\b(?:{_WIDE})\b", text):
        return wide[0]
    found = {}
    for name in _AREA_NAMES:
        if (match := re.search(rf"\b{name}\b", text)) and _asked(text, name):
            found[match.start()] = _AREAS[name]
        text = re.sub(rf"\b{name}\b", lambda m: " " * len(m[0]), text)
    return " or ".join(found[start] for start in sorted(found)) or None


def _elsewhere(message: str) -> str | None:
    match = _ELSEWHERE.search(message)
    if not match or _NOT_A_PLACE.match(plain(match[1])):
        return None
    return match[1].strip(" .'-")


def parse_search(message: str) -> dict[str, Any]:
    """Return the filters stated in a message, using the field names of ``SearchCriteria``."""
    text = _text(message)
    found: dict[str, Any] = dict(_price(text))
    if place := _places(text) or _elsewhere(message):
        found["city"] = place
    small = re.search(_SMALL, text)
    low, high = (None, 1) if small else _count(text, _ROOM)
    # "2 bathrooms" is a minimum, because nobody refuses a third one
    baths, most_baths = _count(text, _BATH)
    limits = {
        "min_bedrooms": low,
        "max_bedrooms": high,
        "min_bathrooms": baths,
        "max_bathrooms": most_baths if baths is None else None,
    }
    found |= {name: value for name, value in limits.items() if value is not None}
    found |= _size(text)
    kinds = [kind for words, kind in _TYPES if _asked(text, words)]
    if re.search(_EITHER, text):
        if set(kinds) == {"Apartment", "Condo"}:  # the search for apartments includes condos
            found["property_type"] = "Apartment"
    elif kinds and not small:
        found["property_type"] = kinds[0]
        if kinds[0] == "Studio":  # it has no separate bedroom to count
            found = {key: value for key, value in found.items() if "bedrooms" not in key}
    if amenities := [name for pattern, name in AMENITY_WORDS if _asked(text, pattern)]:
        found["amenities"] = amenities
    if _asked(text, _DOGS):
        found["pets"] = "dog"
    elif _asked(text, _CATS):
        found["pets"] = "cat"
    return found


_LIMIT = rf"(?P<limit>\b(?:{_AT_MOST}|{_AT_LEAST})\s*(?:an?\s+)?)?"
_FILTERS = [
    _SMALL,
    rf"\b(?:{_WIDE}|{_AREA}(?:\s+or\s+{_AREA})*)\b",
    rf"{_LIMIT}{_SIZE}{_AFTER}",
    rf"(?:\bbetween\s+)?{_RANGE}(?:{_ROOM}|{_BATH})",
    rf"{_LIMIT}\b{_COUNT}\s*(?:{_ROOM}|{_BATH}){_AFTER}",
    rf"\b(?:(?:(?:i|we) have\s+(?:an?|{_NUMBER})|my|our)\s+)?(?:small\s+)?(?:{_DOGS}|{_CATS})\b",
    rf"\b(?:{_KIND}|{'|'.join(words for words, _ in AMENITY_WORDS)})\b",
]
# Words that only join filters. "The studio in Brickell" is one home, "do they accept dogs?" is a
# question and "I rent a studio" is about today, so articles and bare verbs are out.
_JOINING = (
    r"and?|a|at|dollars|florida|fl|for|friendly|in|mo(?:nth(?:ly)?)?|near|of|ok(?:ay)?|or|per|please|"
    r"(?<!\bi )(?<!\bwe )rent|with|allowed|(?:accept|allow)ing|"
    r"(?:that|which) (?:accept|allow|ha)\w*"
)
# "*+" never tries a word again in another way. With "*", a message that repeats a word of the
# list can take hours to read.
_GLUE = re.compile(rf"(?:\W|\b(?:{_JOINING})\b)*+")
# What people say around the filters when they ask for a home, and changes none of them. "The 2
# bedroom one" and "my condo" are homes that already exist, so articles and possessives are out.
# "I live in Brickell" is about today too, unlike "I want to live in Brickell".
_ASKING = (
    r"hi there|hi|hello|hey|good (?:morning|afternoon|evening)|thanks|thank you|"
    r"i am|i'm|i'd|i|we are|we're|we'd|we|would|to (?:live|move)|to|want|need|like|"
    r"look(?:ing)?|find|search(?:ing)?|show|help|me|us|see|(?:can|could) you|"
    r"do you have|is there|are there|some|any|something|anything|available|place|home|options?|"
    r"cheap|affordable"
)
_REQUEST = re.compile(rf"(?:\W|\b(?:{_JOINING}|{_ASKING})\b)*+")


def _joined(money: re.Match[str]) -> str:
    """Remove a rent, but keep a bare number: "apartment 1203" may be an address."""
    stated = money["limit"] or money["cur"] or money["mult"]
    return " " if stated and _amount(money) is not None else money[0]


def _without_filters(message: str) -> str:
    text = _text(message)
    if place := _elsewhere(message):
        text = text.replace(plain(place), " ")
    _, text = _rent_range(text)
    for pattern in _FILTERS:
        text = re.sub(pattern, " ", text)
    return re.sub(_LIMIT + _MONEY + _AFTER, _joined, text)


def only_filters(message: str) -> bool:
    """Tell whether a message says which homes to look for, and nothing else.

    "2 bedrooms in Austin, TX" does. "Is the studio in Brickell near the metro?" asks something.
    """
    found = parse_search(message)
    kinds = {field.rsplit("_", 1)[-1] for field in found}  # both limits of the rent are one filter
    homes = "city" in kinds or ("price" in kinds and kinds & {"type", "bedrooms"})
    if len(kinds) < 2 or not homes:
        return False
    return bool(_GLUE.fullmatch(_without_filters(message)))


def fully_read(message: str) -> bool:
    """Tell whether these rules understand every word of a request for a home.

    They do in "Hi, I'm looking for 2 bedrooms in Brickell". In "I make 8k and work in Brickell"
    the words around the amount and the place change what they mean, and only a model can tell. The
    same goes for "a loft or a house", because the filters cannot express it.
    """
    rest = _without_filters(message)
    return bool(_REQUEST.fullmatch(rest)) and not re.search(r"\bor\b", rest)
