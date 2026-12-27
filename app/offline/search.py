"""Alex without a model: reads the filters with rules and reports what was found."""

import re

from app.agents.base import Outcome
from app.agents.deps import AgentDeps
from app.data import DataSourceUnavailable, UnsupportedSearch
from app.data.source import SortOrder
from app.models import SearchCriteria
from app.nlu import Language, parse_search, plain, read_intent
from app.texts.formats import AMENITIES, TYPES, Text, area, join, money, name, number
from app.tools import (
    CannotHandOver,
    FilterName,
    SearchReport,
    SearchRequest,
    hand_over,
    run_search,
)

_MORE = re.compile(
    r"\b(?:mais opcoes|mostr\w+ mais|ver mais|outras opcoes|more options|show (?:me )?more|"
    r"other options|mas opciones|ver mas|muestrame mas|otras opciones|next|proximas?)\b"
)
_CHEAPER = re.compile(r"\b(?:mais barat\w+|cheaper|less expensive|mas barat\w+|mas economic\w+)\b")
_SIMILAR = re.compile(r"\b(?:parecid[oa]s?|semelhantes?|similar(?:es)?|like (?:this|it|that))\b")
_YES = re.compile(r"(?:sim|quero|claro|yes|sure|please|si|por favor|ok|quiero|[\s,.!])+")
_ORDERS: list[tuple[re.Pattern[str], SortOrder]] = [
    (re.compile(r"\b(?:maior(?:es)?|largest|biggest|mas grandes?)\b"), "largest"),
    (re.compile(r"\b(?:mais recentes?|newest|latest|mas recientes?)\b"), "newest"),
    # "The cheapest" asks for an order. "Cheaper" asks for less than what is on screen.
    (re.compile(r"\b(?:(?:o|a|os|as|el|la|los|las) ma[i]?s barat\w+|cheapest)\b"), "cheapest"),
]
_START_OVER = re.compile(
    r"\b(?:nova busca|comecar de novo|do zero|start over|new search|nueva busqueda|de cero)\b"
)
_ANY = r"\b(?:qualquer|tanto faz|sem limite de|any|no|cualquier|sin limite de)\s+(?:o |a |el |la )?"
_DROP: list[tuple[re.Pattern[str], FilterName]] = [
    (re.compile(_ANY + r"(?:preco|valor|price|budget|precio)\b"), "price"),
    (re.compile(_ANY + r"(?:bairro|lugar|regiao|area|neighborhood|place|barrio|zona)\b"), "place"),
    (re.compile(_ANY + r"(?:tipo|type)\b"), "property_type"),
]

_FILTERS: dict[FilterName, Text] = {
    "place": {"en": "the area", "pt": "a região", "es": "la zona"},
    "price": {"en": "the price limit", "pt": "o limite de preço", "es": "el límite de precio"},
    "bedrooms": {
        "en": "the number of bedrooms",
        "pt": "o número de quartos",
        "es": "el número de habitaciones",
    },
    "bathrooms": {
        "en": "the number of bathrooms",
        "pt": "o número de banheiros",
        "es": "el número de baños",
    },
    "size": {"en": "the size", "pt": "o tamanho", "es": "el tamaño"},
    "property_type": {
        "en": "the type of home",
        "pt": "o tipo de imóvel",
        "es": "el tipo de inmueble",
    },
    "amenities": {"en": "the amenities", "pt": "as comodidades", "es": "las comodidades"},
    "pets": {
        "en": "the pet requirement",
        "pt": "a exigência de aceitar animais",
        "es": "el requisito de aceptar mascotas",
    },
}

_TEXTS: dict[str, Text] = {
    "help": {
        "en": "I can search by area, rent, bedrooms, type, amenities and pets. For example: "
        "2 bedrooms in Brickell up to $6,000 with a pool.",
        "pt": "Posso buscar por região, aluguel, quartos, tipo, comodidades e animais. Por "
        "exemplo: 2 quartos em Brickell até US$ 6.000 com piscina.",
        "es": "Puedo buscar por zona, alquiler, habitaciones, tipo, comodidades y mascotas. Por "
        "ejemplo: 2 habitaciones en Brickell hasta US$ 6.000 con piscina.",
    },
    "which": {
        "en": "Which one? Tell me its number, from 1 to {n}.",
        "pt": "Qual delas? Me diga o número, de 1 a {n}.",
        "es": "¿Cuál? Dime el número, del 1 al {n}.",
    },
    "choose_first": {
        "en": "To visit a home we need to choose one first. Which area and price do you have in "
        "mind?",
        "pt": "Para marcar uma visita, primeiro precisamos escolher um imóvel. Que região e preço "
        "você tem em mente?",
        "es": "Para visitar un inmueble primero tenemos que elegir uno. ¿Qué zona y precio tienes "
        "en mente?",
    },
    "one": {
        "en": "I found 1 option{filters}, for {low} a month. Would you like to know more about it?",
        "pt": "Encontrei 1 opção{filters}, por {low} ao mês. Quer saber mais sobre ela?",
        "es": "Encontré 1 opción{filters}, por {low} al mes. ¿Quieres saber más sobre ella?",
    },
    "many": {
        "en": "I found {total} options{filters}. These go from {low} to {high} a month. Which one "
        "would you like to know more about?",
        "pt": "Encontrei {total} opções{filters}. Estas vão de {low} a {high} ao mês. Sobre qual "
        "delas você quer saber mais?",
        "es": "Encontré {total} opciones{filters}. Estas van de {low} a {high} al mes. ¿Sobre cuál "
        "quieres saber más?",
    },
    "next": {
        "en": "Here are options {first} to {last} of {total}. Which one would you like to know "
        "more about?",
        "pt": "Aqui estão as opções {first} a {last} de {total}. Sobre qual delas você quer saber "
        "mais?",
        "es": "Aquí están las opciones {first} a {last} de {total}. ¿Sobre cuál quieres saber más?",
    },
    "end": {
        "en": "You have already seen all {total} options with these filters. Would you like to "
        "change one of them?",
        "pt": "Você já viu todas as {total} opções com esses filtros. Quer mudar algum deles?",
        "es": "Ya viste las {total} opciones con estos filtros. ¿Quieres cambiar alguno?",
    },
    "none": {
        "en": "I found nothing{filters}.",
        "pt": "Não encontrei nada{filters}.",
        "es": "No encontré nada{filters}.",
    },
    "without": {
        "en": "Without {filter} I find {count}.",
        "pt": "Sem {filter} encontro {count}.",
        "es": "Sin {filter} encuentro {count}.",
    },
    "closest": {
        "en": "The rent closest to the limit is {rent}.",
        "pt": "O aluguel mais próximo do limite é de {rent}.",
        "es": "El alquiler más cercano al límite es de {rent}.",
    },
    "change": {
        "en": "Would you like to change that?",
        "pt": "Quer mudar isso?",
        "es": "¿Quieres cambiar eso?",
    },
    "several": {
        "en": "Changing a single filter is not enough. Shall we loosen two of them?",
        "pt": "Mudar um filtro só não resolve. Vamos afrouxar dois deles?",
        "es": "Cambiar un solo filtro no alcanza. ¿Aflojamos dos?",
    },
    "areas": {
        "en": "This catalogue only covers {areas}.",
        "pt": "Este catálogo só cobre {areas}.",
        "es": "Este catálogo solo cubre {areas}.",
    },
    "not_checked": {
        "en": "The source says nothing about {items}, so check that with the listing office.",
        "pt": "A fonte não informa nada sobre {items}, então confirme isso com a imobiliária.",
        "es": "La fuente no dice nada sobre {items}, así que confírmalo con la inmobiliaria.",
    },
    "unavailable": {
        "en": "Live listings are not available right now. Please try again later.",
        "pt": "Os anúncios reais não estão disponíveis agora. Tente de novo mais tarde.",
        "es": "Los anuncios reales no están disponibles ahora. Inténtalo más tarde.",
    },
    "unsupported": {
        "en": "I search live listings in one city at a time, with its state, as in Austin, TX. Lofts "
        "and penthouses do not exist there as a type.",
        "pt": "Em anúncios reais eu busco uma cidade por vez, com o estado, como em Austin, TX. "
        "Loft e cobertura não existem lá como tipo.",
        "es": "En anuncios reales busco una ciudad a la vez, con su estado, como en Austin, TX. Loft "
        "y ático no existen allí como tipo.",
    },
    "contradiction": {
        "en": "The minimum is higher than the maximum. What are the two values?",
        "pt": "O mínimo ficou maior que o máximo. Quais são os dois valores?",
        "es": "El mínimo quedó mayor que el máximo. ¿Cuáles son los dos valores?",
    },
}


_PETS: dict[str, Text] = {
    "dog": {"en": "dogs", "pt": "cachorro", "es": "perros"},
    "cat": {"en": "cats", "pt": "gato", "es": "gatos"},
}
_ROOMS: dict[Language, tuple[str, str, str]] = {  # both limits, only the lower, only the upper
    "en": ("{low:g} to {high:g} {rooms}", "{low:g} or more {rooms}", "up to {high:g} {rooms}"),
    "pt": ("{low:g} a {high:g} {rooms}", "{low:g} ou mais {rooms}", "até {high:g} {rooms}"),
    "es": ("{low:g} a {high:g} {rooms}", "{low:g} o más {rooms}", "hasta {high:g} {rooms}"),
}


def _rooms(
    low: float | None, high: float | None, noun: str, plural: str, language: Language
) -> str:
    """Write "2 quartos", "2 a 3 quartos", "3 ou mais quartos" or "até 2 quartos"."""
    if low is not None and low == high:
        return f"{low:g} {noun if low == 1 else plural}"
    both, least, most = _ROOMS[language]
    form = most if not low else least if high is None else both
    return form.format(low=low, high=high, rooms=plural)


def describe_filters(criteria: SearchCriteria, language: Language) -> str:
    """Return the filters as the end of a sentence, such as " em Brickell, com 2 quartos"."""
    place, most, least, having = {
        "en": ("in", "up to", "from", "with"),
        "pt": ("em", "até", "a partir de", "com"),
        "es": ("en", "hasta", "desde", "con"),
    }[language]
    bedrooms, bathrooms = {
        "en": (("bedroom", "bedrooms"), ("bathroom", "bathrooms")),
        "pt": (("quarto", "quartos"), ("banheiro", "banheiros")),
        "es": (("habitación", "habitaciones"), ("baño", "baños")),
    }[language]
    found = []
    if criteria.property_type:
        kind = name(TYPES, criteria.property_type, language)
        found.append({"en": "of type", "pt": "do tipo", "es": "de tipo"}[language] + f" {kind}")
    if criteria.city:
        found.append(f"{place} {criteria.city}")
    for low, high, nouns in (
        (criteria.min_bedrooms, criteria.max_bedrooms, bedrooms),
        (criteria.min_bathrooms, criteria.max_bathrooms, bathrooms),
    ):
        if low or high:
            found.append(f"{having} {_rooms(low, high, *nouns, language)}")
    for low, high, written in (
        (criteria.min_price, criteria.max_price, money),
        (criteria.min_square_footage, criteria.max_square_footage, area),
    ):
        if low is not None:
            found.append(f"{least} {written(low, language)}")
        if high is not None:
            found.append(f"{most} {written(high, language)}")
    if criteria.amenities:
        items = [name(AMENITIES, item, language) for item in criteria.amenities]
        found.append(f"{having} {join(items, language)}")
    if criteria.pets:
        accepting = {"en": "accepting", "pt": "que aceita", "es": "que acepta"}[language]
        found.append(f"{accepting} {_PETS[criteria.pets][language]}")
    return f" {', '.join(found)}" if found else ""


def _describe(report: SearchReport, language: Language) -> str:
    applied, unchecked = report.by_evidence()
    filters = describe_filters(applied, language)
    if report.total == 0:
        sentences = [_TEXTS["none"][language].format(filters=filters)]
        if report.known_areas:
            areas = join(report.known_areas, language)
            sentences.append(_TEXTS["areas"][language].format(areas=areas))
        elif report.without_filter:
            best = sorted(report.without_filter.items(), key=lambda item: -item[1])[:2]
            sentences += [
                _TEXTS["without"][language].format(filter=_FILTERS[key][language], count=count)
                for key, count in best
            ]
            if report.closest_rent:
                rent = money(report.closest_rent, language)
                sentences.append(_TEXTS["closest"][language].format(rent=rent))
            sentences.append(_TEXTS["change"][language])
        else:
            sentences.append(_TEXTS["several"][language])
        return " ".join(sentences)
    if not report.listings:
        return _TEXTS["end"][language].format(total=report.total)
    rents = [p.price for p in report.listings if p.price is not None] or [0]
    key = "next" if report.more_asked else ("one" if report.total == 1 else "many")
    text = _TEXTS[key][language].format(
        total=number(report.total, language),
        filters=filters,
        low=money(min(rents), language),
        high=money(max(rents), language),
        first=report.first_number,
        last=report.last_number,
    )
    if not report.not_checked:
        return text
    items = [name(AMENITIES, item, language) for item in unchecked.amenities]
    items += [_PETS[unchecked.pets][language]] if unchecked.pets else []
    return f"{text} {_TEXTS['not_checked'][language].format(items=join(items, language))}"


def _read(deps: AgentDeps) -> SearchRequest | None:
    """Turn the message into a search, or return None when it is about something else."""
    text, state, listing = plain(deps.message), deps.state, deps.listing
    found = parse_search(deps.message)
    remove = [filter_name for pattern, filter_name in _DROP if pattern.search(text)]
    order: SortOrder | None = None
    for pattern, wanted in _ORDERS:
        if pattern.search(text):
            order = wanted
            break
    cheaper = order != "cheapest" and _CHEAPER.search(text) and "max_price" not in found
    if cheaper:
        prices = [p.price for p in deps.results.values() if p.price]
        if reference := (listing.price if listing else min(prices, default=None)):
            found["max_price"] = int(reference) - 1
    if listing and (_SIMILAR.search(text) or (cheaper and not state.criteria.active())):
        found = {"city": listing.city, "state": listing.state} | found
        if listing.bedrooms is not None:
            rooms = int(listing.bedrooms)
            found = {"min_bedrooms": rooms, "max_bedrooms": rooms} | found
    if found or remove or order:
        start_over = bool(_START_OVER.search(text))
        return SearchRequest(**found, remove=remove, order=order, start_over=start_over)
    if _MORE.search(text) and state.result_ids:
        return SearchRequest(more=True)
    return None


def _accept(deps: AgentDeps) -> Outcome:
    """Answer "yes" to "which of them would you like to know more about?"."""
    count, language = len(deps.state.result_ids), deps.state.language
    if count == 1:
        try:
            return hand_over(deps, "property_agent", "wants to know more about the result", 1)
        except CannotHandOver:
            pass
    return _TEXTS["which" if count else "help"][language].format(n=count)


async def answer_search(deps: AgentDeps) -> Outcome:
    """Search what the message asks for, or explain what can be asked."""
    language = deps.state.language
    if deps.state.total_found and _YES.fullmatch(plain(deps.message)):
        return _accept(deps)
    request = _read(deps)
    if request is None:
        wants_visit = read_intent(deps.message) == "visit"
        return _TEXTS["choose_first" if wants_visit else "help"][language]
    arguments = request.model_dump(mode="json", exclude_defaults=True)
    with deps.trace.tool(deps.agent, "search_properties", arguments) as call:
        try:
            report = await run_search(deps, request)
        except (DataSourceUnavailable, UnsupportedSearch) as error:
            call.result = str(error)
            unavailable = isinstance(error, DataSourceUnavailable)
            return _TEXTS["unavailable" if unavailable else "unsupported"][language]
        except ValueError:
            call.result = "invalid filters"
            return _TEXTS["contradiction"][language]
        call.result = f"{report.total} found, {len(report.listings)} shown"
    return _describe(report, language)
