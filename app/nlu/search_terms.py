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

# "2,500" or "2500.50". The size is limited, because a wall of digits is not an amount.
_DIGITS = r"\d{1,3}(?:[.,]\d{3}){1,2}(?!\d|[.,]\d{3})|\d{1,7}(?:[.,]\d{1,2})?(?!\d)"
_MONEY = rf"(?P<cur>(?:us|r)?\$|usd)?\s*(?P<num>{_DIGITS})\s*(?P<mult>k\b|mil\b|thousand\b)?"
_NOT_MONEY = r"(?!\s*(?:\+|quarto|dormi|suite|bed|bath|banheiro|bano|habitaci|recamara|cuarto|br\b|bd\b|ba\b|sq|pes\b|pies\b|m2|metro|\d|h\b|:|/))"

_AT_MOST = r"(?:ate|no maximo|maximo(?: de)?|menos (?:de|que)|abaixo de|under|below|up to|at most|max(?:imum)?(?: of)?|less than|no more than|hasta|como maximo|por debajo de|teto de|(?:(?:my|our|meu|nosso|mi|nuestro) )?(?:budget|orcamento|presupuesto)(?: (?:is|of|e|es|de))*)"
_AT_LEAST = r"(?:a partir de|acima de|mais (?:de|que)|no minimo|minimo(?: de)?|pelo menos|over|above|more than|at least|minimum(?: of)?|desde|mas de|por encima de|al menos|como minimo)"

_ROOM = r"(?:bed(?:room)?s?|br|bd|quartos?|dormitorios?|suites?|habitaci(?:on|ones)|recamaras?|cuartos?)\b"
_BATH = r"(?:bath(?:room)?s?|ba|banheiros?|banos?)\b"
_NUMBER = rf"\d{{1,2}}|{'|'.join(_NUMBERS)}"
_COUNT = rf"(?P<count>{_NUMBER})[\s-]*(?P<more>\+|ou mais|or more|o mas)?"
_OR_MORE = r"(?:\s+(?:ou mais|or more|and up|o mas)\b(?! d[eo] | que | than ))"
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

# "Apartamento ou casa" leaves the type open. "Studio apartment" does not.
_KIND = rf"(?:{'|'.join(words for words, _ in _TYPES)})"
_EITHER = rf"\b{_KIND}\s+(?:ou|or|o|e|and|y)\s+(?:(?:uma?|an?|una?)\s+)?{_KIND}\b"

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
    rf"(?P<size>{_DIGITS})\s*"
    r"(?:(?P<metres>m2|mts2|metros (?:quadrados|cuadrados))|sq|pes quadrados|pies cuadrados)"
)
_FEET_IN_A_METRE = 10.7639

# "I don't need parking" and "sem academia" name things the customer does not ask for.
_DENIED = re.compile(
    r"(?:\b(?:nao(?: quero)?|nem|sem|not|without|sin|don'?t(?: want)?|doesn'?t|menos|except|exceto|excepto|"
    r"no (?:quiero|necesito|tengo|hace falta|importa))\b"
    r"(?:(?!\b(?:mas|but|pero|com|with|con|quero|want|quiero)\b)[^,.;])*|\bno )$"
)

# "Ganho 8 mil" and "hoje pago 3 mil" are not the rent that the customer is looking for.
_NOT_A_BUDGET = re.compile(
    r"\b(?:ganho|ganhamos|recebo|recebemos|renda|salario|pago|pagamos|pagando|custava|"
    r"earn|income|salary|(?:i|we) (?:make|pay)|paying|gano|ganamos|cobro|ingresos?|sueldo)\b[^,.;]*$"
)

_DOGS = r"cachorros?|cao|caes|dogs?|perros?|pets?|mascotas?|animais"
_CATS = r"gatos?|cats?"

_AREAS = {plain(area): area for area in CATALOGUE_AREAS}
_AREAS |= {plain(city): city for city, _ in CATALOGUE_AREAS.values()}
_AREAS["downtown"] = "Downtown Miami"
_AREA_NAMES = sorted(_AREAS, key=len, reverse=True)
_AREA = rf"(?:{'|'.join(_AREA_NAMES)})"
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
            value = _amount(match, alone=True)
            if value is not None and not _NOT_A_BUDGET.search(text[: match.start()]):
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
    match = re.search(rf"{limit}\b{_COUNT}\s*{unit}(?P<after>{_OR_MORE})?", text)
    if not match:
        return None, None
    value = _number(match["count"])
    if match["most"]:
        return None, value
    return value, None if match["least"] or match["more"] or match["after"] else value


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
    found = []
    for name in _AREA_NAMES:
        if _asked(text, name):
            found.append(_AREAS[name])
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
    kind = next((kind for words, kind in _TYPES if _asked(text, words)), None)
    if kind and not re.search(_EITHER, text):
        found["property_type"] = kind
        if kind == "Studio":  # it has no separate bedroom to count
            found = {key: value for key, value in found.items() if "bedrooms" not in key}
    if amenities := [name for pattern, name in AMENITY_WORDS if _asked(text, pattern)]:
        found["amenities"] = amenities
    if _asked(text, _DOGS):
        found["pets"] = "dog"
    elif _asked(text, _CATS):
        found["pets"] = "cat"
    return found


_LIMIT = rf"(?P<limit>\b(?:{_AT_MOST}|{_AT_LEAST})\s*)?"
_FILTERS = [
    rf"\b(?:{_WIDE}|{_AREA}(?:\s+(?:ou|or)\s+{_AREA})*)\b",
    rf"{_LIMIT}{_SIZE}\w*(?:\s+(?:ft|feet)\b)?",
    rf"{_RANGE}(?:{_ROOM}|{_BATH})",
    rf"{_LIMIT}\b{_COUNT}\s*(?:{_ROOM}|{_BATH}){_OR_MORE}?",
    r"\b(?:(?:(?:tenho|temos|tengo|tenemos|i have|we have)\s+(?:uma?|an?|una?|\d)|my|our|meus?|"
    rf"minhas?|nosso|mis?|nuestro)\s+)?(?:{_DOGS}|{_CATS})\b",
    rf"\b(?:{_KIND}|{'|'.join(words for words, _ in AMENITY_WORDS)})\b",
]
# Words that only join filters. "O studio em Brickell" and "a de Brickell" are one home, and
# "aceita cachorro?" is a question, so definite articles and bare verbs are out.
_JOINING = (
    r"a(?!\s+(?:d[aeo]|em|que|com)\b)|al|alquil\w+|alug\w+|and?|ao|com|con|de|dol\w+|e|em|"
    r"en|fl|florida|for|friendly|in|mensa\w+|mes|month|na|near|no|of|or|ou|para|per|please|"
    r"por(?: favor)?|rent|uma?|una?|with|y|aceite[mn]?|aceitando|acepten?|(?:accept|allow)ing|"
    r"(?:que|that|which) (?:aceit|acc?ept|allow|te[mn]|ha)\w*"
)
# "*+" never tries a word again in another way. With "*", a message that repeats a word of the
# list can take hours to read.
_GLUE = re.compile(rf"(?:\W|\b(?:{_JOINING})\b)*+")
# What people say around the filters when they ask for a home, and changes none of them. "The 2
# bedroom one" and "my condo" are homes that already exist, so articles and possessives are out.
_ASKING = (
    r"oi|ola|hi|hello|hey|hola|bom dia|boa (?:tarde|noite)|buen[oa]s (?:dias|tardes|noches)|"
    r"good (?:morning|afternoon|evening)|obrigad[oa]|gracias|thanks|thank you|"
    r"eu|i am|i'm|i'd|i|we are|we're|we|would|yo|estou|estamos|estoy|to|quero|queremos|queria|"
    r"gostaria|preciso|precisamos|procur(?:o|amos|ando)|busc(?:o|amos|ando)|quiero|quisiera|"
    r"necesit(?:o|amos)|want|need|like|look(?:ing)?|find|search(?:ing)?|show|me gustaria|me|"
    r"mostr[ae]|muestrame|ver|see|encontrar|morar|vivir|tem|tienen?|hay|"
    r"do you have|is there|are there|un[oa]s|uns|some|any|"
    r"algu(?:m|ma|n|na|no|ns|mas|nos|nas)|algo|lugar|place|home|imove(?:l|is)|inmuebles?|"
    r"opc\w+|options?"
)
_REQUEST = re.compile(rf"(?:\W|\b(?:{_JOINING}|{_ASKING})\b)*+")


def _joined(money: re.Match[str]) -> str:
    """Remove a rent, but keep a bare number: "apartamento 1203" may be an address."""
    stated = money["limit"] or money["cur"] or money["mult"]
    return " " if stated and _amount(money) is not None else money[0]


def _without_filters(message: str) -> str:
    text = plain(message)
    if place := _elsewhere(message):
        text = text.replace(plain(place), " ")
    for pattern in _FILTERS:
        text = re.sub(pattern, " ", text)
    return re.sub(_LIMIT + _MONEY, _joined, text)


def only_filters(message: str) -> bool:
    """Tell whether a message says which homes to look for, and nothing else.

    "2 quartos em Austin, TX" does. "Studio em Brickell fica perto do metrô?" asks something.
    """
    found = parse_search(message)
    kinds = {field.rsplit("_", 1)[-1] for field in found}  # both limits of the rent are one filter
    homes = "city" in kinds or ("price" in kinds and kinds & {"type", "bedrooms"})
    if len(kinds) < 2 or not homes:
        return False
    return bool(_GLUE.fullmatch(_without_filters(message)))


def fully_read(message: str) -> bool:
    """Tell whether these rules understand every word of a request for a home.

    They do in "Oi, procuro 2 quartos em Brickell". In "ganho 8 mil e trabalho em Brickell" the
    words around the amount and the place change what they mean, and only a model can tell. The same
    goes for "a studio or 1 bedroom", because the filters cannot express it.
    """
    rest = _without_filters(message)
    return bool(_REQUEST.fullmatch(rest)) and not re.search(r"\b(?:ou|or)\b", rest)
