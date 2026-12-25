"""Reads search filters from a sentence such as "2 quartos em Brickell até 3 mil"."""

import re
from typing import Any

from app.data.locations import CATALOGUE_AREAS

from .language import plain

_NUMBERS = {
    "um": 1, "uma": 1, "one": 1, "un": 1, "una": 1, "uno": 1,
    "dois": 2, "duas": 2, "two": 2, "dos": 2,
    "tres": 3, "three": 3,
    "quatro": 4, "four": 4, "cuatro": 4,
    "cinco": 5, "five": 5,
}  # fmt: skip

_MONEY = r"(?P<cur>(?:us|r)?\$|usd)?\s*(?P<num>\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(?P<mult>k\b|mil\b|thousand\b)?"
_NOT_MONEY = r"(?!\s*(?:\+|quarto|dormi|suite|bed|bath|banheiro|bano|habitaci|recamara|cuarto|br\b|bd\b|ba\b|sq|pes\b|pies\b|m2|metro|\d|h\b|:|/))"

_AT_MOST = r"(?:ate|no maximo|maximo(?: de)?|menos (?:de|que)|abaixo de|under|below|up to|at most|max(?:imum)?(?: of)?|less than|no more than|hasta|como maximo|por debajo de|teto de|(?:budget|orcamento|presupuesto)(?: (?:is|of|e|es|de))*)"
_AT_LEAST = r"(?:a partir de|acima de|mais (?:de|que)|no minimo|minimo(?: de)?|pelo menos|over|above|more than|at least|minimum(?: of)?|desde|mas de|por encima de|al menos|como minimo)"

_ROOM = r"(?:bed(?:room)?s?|br|bd|quartos?|dormitorios?|suites?|habitaci(?:on|ones)|recamaras?|cuartos?)\b"
_BATH = r"(?:bath(?:room)?s?|ba|banheiros?|banos?)\b"
_COUNT = rf"(?P<count>\d+|{'|'.join(_NUMBERS)})[\s-]*(?P<more>\+|ou mais|or more|o mas)?"

_TYPES = [
    (r"studios?|kitnets?|kitinetes?|estudios?", "Studio"),
    (r"penthouses?|coberturas?|aticos?", "Penthouse"),
    (r"lofts?", "Loft"),
    (r"townhouses?|sobrados?", "Townhouse"),
    (r"condos?|condominios?", "Condo"),
    (r"houses?|casas?|chalets?", "House"),
    (r"apartments?|apartamentos?|aptos?|apts?|flats?|pisos?|departamentos?", "Apartment"),
]

AMENITY_WORDS = [
    (r"piscina|pool", "pool"),
    (r"academia|gym|gimnasio", "gym"),
    (r"garagem|garage|garaje|parking|vagas?|estacionamen?i?ento|cochera", "parking"),
    (r"vista (?:para|pro|do|al|a) (?:o )?mar|ocean ?view|sea view|frente (?:ao|al) mar", "ocean_view"),
    (r"lavanderia|laundry", "laundry"),
    (r"porteiro|portaria|doorman|portero", "doorman"),
    (r"spa", "spa"),
    (r"churrasqueira|bbq|barbacoa|parrilla", "bbq_area"),
    (r"quadra de tenis|tennis|cancha de tenis", "tennis_court"),
    (r"carregador|ev charg\w*|carro eletrico|cargador", "ev_charging"),
]  # fmt: skip

_WIDE = r"greater miami|miami area|south florida|sul da florida|regiao de miami|grande miami|sur de florida|gran miami|area de miami"


def _value(digits: str, multiplier: str | None) -> float:
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", digits):
        value = float(re.sub(r"[.,]", "", digits))
    else:
        value = float(digits.replace(",", "."))
    return value * 1000 if multiplier else value


# "in Austin, TX": a capitalised name after a preposition, in a place this file does not know.
_ELSEWHERE = re.compile(
    r"\b(?:in|near|em|en|no|na|perto de|cerca de)\s+"
    r"((?:[A-Z][\w.'-]*\s?){1,3}(?:,\s*[A-Z]{2}\b)?)"
)
_NOT_A_PLACE = re.compile(
    r"^(?:jan|feb|fev|mar|apr|abr|may|mai|jun|jul|aug|ago|sep|set|oct|out|nov|dec|dez|dic|ene|"
    r"mon|tue|wed|thu|fri|sat|sun|segunda|terca|quarta|quinta|sexta|sabado|domingo|lunes|martes|"
    r"miercoles|jueves|viernes|us\b|usd)"
)


def _amount(match: re.Match[str]) -> int | None:
    value = _value(match["num"], match["mult"])
    # A bare small number is a count of something, not a rent.
    return round(value) if match["cur"] or value >= 300 else None


def _price(text: str) -> dict[str, int]:
    money = _MONEY + _NOT_MONEY
    second = re.sub(r"\?P<(\w+)>", r"?P<\g<1>2>", money)
    if two := re.search(
        rf"(?:entre|between|from|de)\s+{_MONEY}\s*(?:e|and|y|a|to|ate|hasta|-)\s+{second}", text
    ):
        # In "entre 2 e 3 mil" the multiplier belongs to both numbers.
        low = _value(two["num"], two["mult"] or (two["mult2"] if len(two["num"]) < 3 else None))
        high = _value(two["num2"], two["mult2"])
        if 300 <= low <= high:
            return {"min_price": round(low), "max_price": round(high)}
    found: dict[str, int] = {}
    for prefix, name in ((_AT_LEAST, "min_price"), (_AT_MOST, "max_price")):
        match = re.search(rf"\b{prefix}\s*{money}", text)
        if match and (value := _amount(match)) is not None:
            found[name] = value
    if not found:
        for match in re.finditer(rf"(?<![\w.,#]){money}", text):
            if (value := _amount(match)) is not None:
                return {"max_price": value}
    return found


def _count(text: str, unit: str) -> tuple[int, bool] | None:
    match = re.search(rf"(?:\b(?P<least>{_AT_LEAST})\s*)?\b{_COUNT}\s*{unit}", text)
    if not match:
        return None
    raw = match["count"]
    value = int(raw) if raw.isdigit() else _NUMBERS[raw]
    return value, bool(match["least"] or match["more"])


def _places(text: str) -> str | None:
    if wide := re.search(rf"\b(?:{_WIDE})\b", text):
        return wide[0]
    names = {plain(area): area for area in CATALOGUE_AREAS}
    names |= {plain(city): city for city, _ in CATALOGUE_AREAS.values()}
    names["downtown"] = "Downtown Miami"
    found = []
    for name in sorted(names, key=len, reverse=True):
        text, hits = re.subn(rf"\b{name}\b", " ", text)
        if hits:
            found.append(names[name])
    return ", ".join(found) or None


def _elsewhere(message: str) -> str | None:
    match = _ELSEWHERE.search(message)
    if not match or _NOT_A_PLACE.match(plain(match[1])):
        return None
    return match[1].strip(" .'-")


def parse_search(message: str) -> dict[str, Any]:
    """Return the filters stated in a message, using the field names of ``SearchCriteria``."""
    text = plain(message)
    found: dict[str, Any] = dict(_price(text))
    if place := _places(text) or _elsewhere(message):
        found["city"] = place
    if rooms := _count(text, _ROOM):
        value, at_least = rooms
        found["min_bedrooms"] = value
        if not at_least:
            found["max_bedrooms"] = value
    if baths := _count(text, _BATH):
        found["min_bathrooms"] = baths[0]
    for pattern, kind in _TYPES:
        if re.search(rf"\b(?:{pattern})\b", text):
            found["property_type"] = kind
            break
    amenities = [name for pattern, name in AMENITY_WORDS if re.search(rf"\b(?:{pattern})\b", text)]
    if amenities:
        found["amenities"] = amenities
    if re.search(r"\b(?:cachorros?|cao|caes|dogs?|perros?|pets?|mascotas?|animais)\b", text):
        found["pets"] = "dog"
    elif re.search(r"\b(?:gatos?|cats?)\b", text):
        found["pets"] = "cat"
    return found
