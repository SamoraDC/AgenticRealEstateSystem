"""Money, dates and names of things in Portuguese, English and Spanish."""

from collections.abc import Sequence
from datetime import date, time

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

TYPES: dict[str, Text] = {
    "Apartment": {"en": "apartment", "pt": "apartamento", "es": "apartamento"},
    "Condo": {"en": "condo", "pt": "condo", "es": "condominio"},
    "House": {"en": "house", "pt": "casa", "es": "casa"},
    "Townhouse": {"en": "townhouse", "pt": "sobrado", "es": "casa adosada"},
    "Studio": {"en": "studio", "pt": "studio", "es": "estudio"},
    "Loft": {"en": "loft", "pt": "loft", "es": "loft"},
    "Penthouse": {"en": "penthouse", "pt": "cobertura", "es": "ático"},
}

AMENITIES: dict[str, Text] = {
    "a/c": {"en": "air conditioning", "pt": "ar-condicionado", "es": "aire acondicionado"},
    "bbq_area": {"en": "barbecue area", "pt": "churrasqueira", "es": "zona de barbacoa"},
    "beach_access": {"en": "beach access", "pt": "acesso à praia", "es": "acceso a la playa"},
    "business_center": {
        "en": "business center",
        "pt": "espaço de trabalho",
        "es": "centro de negocios",
    },
    "children_playground": {"en": "playground", "pt": "parquinho", "es": "parque infantil"},
    "concierge": {"en": "concierge", "pt": "concierge", "es": "conserjería"},
    "doorman": {"en": "doorman", "pt": "portaria", "es": "portero"},
    "ev_charging": {
        "en": "electric car charging",
        "pt": "carregador para carro elétrico",
        "es": "cargador para coche eléctrico",
    },
    "gym": {"en": "gym", "pt": "academia", "es": "gimnasio"},
    "laundry": {"en": "laundry", "pt": "lavanderia", "es": "lavandería"},
    "ocean_view": {"en": "ocean view", "pt": "vista para o mar", "es": "vista al mar"},
    "parking": {"en": "parking", "pt": "vaga de garagem", "es": "estacionamiento"},
    "pet_spa": {"en": "pet spa", "pt": "spa para pets", "es": "spa para mascotas"},
    "pool": {"en": "pool", "pt": "piscina", "es": "piscina"},
    "private_dock": {"en": "private dock", "pt": "píer privativo", "es": "muelle privado"},
    "rooftop": {"en": "rooftop", "pt": "terraço no topo do prédio", "es": "azotea"},
    "smart_home": {"en": "smart home system", "pt": "automação residencial", "es": "domótica"},
    "spa": {"en": "spa", "pt": "spa", "es": "spa"},
    "storage_unit": {"en": "storage unit", "pt": "depósito", "es": "trastero"},
    "tennis_court": {"en": "tennis court", "pt": "quadra de tênis", "es": "cancha de tenis"},
    "valet": {"en": "valet", "pt": "manobrista", "es": "servicio de valet"},
    "wine_cellar": {"en": "wine cellar", "pt": "adega", "es": "bodega de vinos"},
}

UTILITIES: dict[str, Text] = {
    "cable": {"en": "cable TV", "pt": "TV a cabo", "es": "TV por cable"},
    "water": {"en": "water", "pt": "água", "es": "agua"},
    "internet": {"en": "internet", "pt": "internet", "es": "internet"},
    "gas": {"en": "gas", "pt": "gás", "es": "gas"},
    "trash": {"en": "trash collection", "pt": "coleta de lixo", "es": "recogida de basura"},
}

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


def day_name(day: date, language: Language) -> str:
    """Return the day of the week."""
    return _WEEKDAYS[language].split()[day.weekday()]


def long_date(day: date, language: Language) -> str:
    """Write "Tuesday, December 29" in the given language."""
    weekday, month = day_name(day, language), _MONTHS[language].split()[day.month - 1]
    if language == "en":
        return f"{weekday}, {month} {day.day}"
    separator = ", " if language == "pt" else " "
    return f"{weekday}{separator}{day.day} de {month}"


def clock(at: time, language: Language) -> str:
    """Write a time as people of each language do."""
    if language == "en":
        return f"{at:%I:%M %p}".lstrip("0")
    return f"{at:%H:%M}"
