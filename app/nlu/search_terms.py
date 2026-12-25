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
_NUMBER = rf"\d{{1,2}}|{'|'.join(_NUMBERS)}"
_COUNT = rf"(?P<count>{_NUMBER})[\s-]*(?P<more>\+|ou mais|or more|o mas)?"
_RANGE = rf"\b({_NUMBER})\s*(?:-|a|ou|or|o|to|e|and|y)\s*({_NUMBER})[\s-]*"

_TYPES = [
    (r"studios?|kitnets?|kitinetes?|estudios?", "Studio"),
    (r"penthouses?|coberturas?|aticos?", "Penthouse"),
    (r"lofts?", "Loft"),
    (r"townhouses?|sobrados?", "Townhouse"),
    (r"condos?|condominiums?|un condominio|condominios", "Condo"),  # pt "condomínio" is a fee
    (r"houses?|casas?(?! dos? \d)|chalets?", "House"),
    (r"apartments?|apartamentos?|aptos?|apts?|flats?|pisos? en|departamentos?", "Apartment"),
]

AMENITY_WORDS = [
    (r"piscina|pool", "pool"),
    (r"academia|gym|gimnasio", "gym"),
    (r"garagem|garage|garaje|parking|vagas?|estacionamen?i?ento|cochera", "parking"),
    (r"vista (?:(?:para|pro|do|al|a) )?(?:o )?mar|ocean ?view|sea view|frente (?:(?:ao|al) )?mar", "ocean_view"),
    (r"lavanderia|laundry", "laundry"),
    (r"porteiro|portaria|doorman|portero", "doorman"),
    (r"(?<!pet )spa(?! para)", "spa"),
    (r"pet spa|spa para (?:pets|mascotas)", "pet_spa"),
    (r"ar[- ]condicionado|air[- ]condition\w*|a/c|aire acondicionado", "a/c"),
    (r"acesso (?:direto )?a praia|beach access|beachfront|acceso (?:directo )?a la playa", "beach_access"),
    (r"concierge|conserjeria|conserje", "concierge"),
    (r"manobrista|valet", "valet"),
    (r"playground|parquinho|parque infantil", "children_playground"),
    (r"rooftop|azotea", "rooftop"),
    (r"smart home|automacao|domotica", "smart_home"),
    (r"storage|trastero|(?:tem|com)(?: um)? deposito", "storage_unit"),
    (r"adega|wine cellar|(?:cava|bodega) de vinos", "wine_cellar"),
    (r"coworking|business center|centro de negocios", "business_center"),
    (r"(?:private|boat) dock|muelle|pier", "private_dock"),
    (r"churrasqueira|bbq|barbacoa|parrilla", "bbq_area"),
    (r"quadra de tenis|tennis|cancha de tenis", "tennis_court"),
    (r"carregador|ev charg\w*|carro eletrico|cargador", "ev_charging"),
]  # fmt: skip

_SIZE = (
    r"(?P<size>\d{1,3}(?:[.,]\d{3})+|\d+)\s*"
    r"(?:(?P<metres>m2|mts2|metros (?:quadrados|cuadrados))|sq|pes quadrados|pies cuadrados)"
)
_FEET_IN_A_METRE = 10.7639

# "I don't need parking" and "sem academia" name things the customer does not ask for.
_DENIED = re.compile(
    r"(?:\b(?:nao(?: quero)?|nem|sem|not|without|sin|don'?t(?: want)?|doesn'?t|menos|except|exceto|excepto|"
    r"no (?:quiero|necesito|tengo|hace falta|importa))\b"
    r"(?:(?!\b(?:mas|but|pero|com|with|con|quero|want|quiero)\b)[^,.;])*|\bno )$"
)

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


def _price(text: str) -> dict[str, int]:
    money = _MONEY + _NOT_MONEY
    second = re.sub(r"\?P<(\w+)>", r"?P<\g<1>2>", money)
    if two := re.search(
        rf"(?:\b(?:entre|between|from|de)\s+|(?=(?:us)?\$)){_MONEY}"
        rf"\s*(?:e|and|y|a|to|ate|hasta|-)\s*{second}",
        text,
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
            if (value := _amount(match, alone=True)) is not None:
                return {"max_price": value}
    return found


def _number(text: str) -> int:
    return int(text) if text.isdigit() else _NUMBERS[text]


def _count(text: str, unit: str) -> tuple[int | None, int | None]:
    """Return the limits of "2 bedrooms", "3+ bedrooms", "2 or 3 bedrooms" or "up to 2"."""
    if between := re.search(rf"{_RANGE}{unit}", text):
        low, high = sorted((_number(between[1]), _number(between[2])))
        return low, high
    limit = rf"(?:\b(?:(?P<least>{_AT_LEAST})|(?P<most>{_AT_MOST}))\s*)?"
    match = re.search(rf"{limit}\b{_COUNT}\s*{unit}", text)
    if not match:
        return None, None
    value = _number(match["count"])
    if match["most"]:
        return None, value
    return value, None if match["least"] or match["more"] else value


def _size(text: str) -> dict[str, int]:
    """Return the size limits in square feet. A size without a limit is a question, not a filter."""
    for prefix, name in ((_AT_MOST, "max_square_footage"), (_AT_LEAST, "min_square_footage")):
        if match := re.search(rf"\b{prefix}\s*{_SIZE}", text):
            feet = _value(match["size"], None) * (_FEET_IN_A_METRE if match["metres"] else 1)
            return {name: int(feet)}
    return {}


def _places(text: str) -> str | None:
    if wide := re.search(rf"\b(?:{_WIDE})\b", text):
        return wide[0]
    names = {plain(area): area for area in CATALOGUE_AREAS}
    names |= {plain(city): city for city, _ in CATALOGUE_AREAS.values()}
    names["downtown"] = "Downtown Miami"
    found = []
    for name in sorted(names, key=len, reverse=True):
        if _asked(text, name):
            found.append(names[name])
        text = re.sub(rf"\b{name}\b", " ", text)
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
    low, high = (1, 1) if re.search(r"\bquarto e sala\b", text) else _count(text, _ROOM)
    baths, _ = _count(text, _BATH)
    limits = {"min_bedrooms": low, "max_bedrooms": high, "min_bathrooms": baths}
    found |= {name: value for name, value in limits.items() if value is not None}
    found |= _size(text)
    for pattern, kind in _TYPES:
        if _asked(text, pattern):
            found["property_type"] = kind
            break
    if amenities := [name for pattern, name in AMENITY_WORDS if _asked(text, pattern)]:
        found["amenities"] = amenities
    if _asked(text, "cachorros?|cao|caes|dogs?|perros?|pets?|mascotas?|animais"):
        found["pets"] = "dog"
    elif _asked(text, "gatos?|cats?"):
        found["pets"] = "cat"
    return found
