"""Alex without a model: reads the filters with rules and reports what was found."""

import re

from app.agents.base import Outcome
from app.agents.deps import AgentDeps
from app.data import DataSourceError
from app.models import SearchCriteria
from app.nlu import Language, parse_search, plain, read_intent
from app.texts.formats import AMENITIES, TYPES, Text, join, money, name, number
from app.tools import FilterName, SearchReport, SearchRequest, run_search

_MORE = re.compile(
    r"\b(?:mais opcoes|mostr\w+ mais|ver mais|outras opcoes|more options|show (?:me )?more|"
    r"other options|mas opciones|ver mas|muestrame mas|otras opciones|next|proximas?)\b"
)
_CHEAPER = re.compile(r"\b(?:mais barat\w+|cheaper|less expensive|mas barat\w+|mas economic\w+)\b")
_LARGEST = re.compile(r"\b(?:maior(?:es)?|largest|biggest|mas grandes?)\b")
_NEWEST = re.compile(r"\b(?:mais recentes?|newest|latest|mas recientes?)\b")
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
        "en": "Without {filter} there would be {count}.",
        "pt": "Sem {filter} seriam {count}.",
        "es": "Sin {filter} serían {count}.",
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
        "en": "The source does not publish amenities or pet rules, so check them with the "
        "listing office.",
        "pt": "A fonte não publica comodidades nem regras sobre animais, então confirme isso com a "
        "imobiliária.",
        "es": "La fuente no publica comodidades ni reglas sobre mascotas, así que confírmalo con "
        "la inmobiliaria.",
    },
    "failed": {
        "en": "I could not search now. {reason}",
        "pt": "Não consegui buscar agora. Motivo informado pela fonte: {reason}",
        "es": "No pude buscar ahora. Motivo informado por la fuente: {reason}",
    },
}


def describe_filters(criteria: SearchCriteria, language: Language) -> str:
    """Return the filters as the end of a sentence, such as " em Brickell, com 2 quartos"."""
    words = {
        "en": ("in", "up to", "from", "with", "bedroom", "bedrooms", "or more", "bathrooms"),
        "pt": ("em", "até", "a partir de", "com", "quarto", "quartos", "ou mais", "banheiros"),
        "es": ("en", "hasta", "desde", "con", "habitación", "habitaciones", "o más", "baños"),
    }[language]
    place, most, least, having, room, rooms, or_more, baths = words
    found = []
    if criteria.property_type:
        kind = name(TYPES, criteria.property_type, language)
        found.append({"en": "of type", "pt": "do tipo", "es": "de tipo"}[language] + f" {kind}")
    if criteria.city:
        found.append(f"{place} {criteria.city}")
    low, high = criteria.min_bedrooms, criteria.max_bedrooms
    if low is not None and low == high and low > 0:
        found.append(f"{having} {low:g} {room if low == 1 else rooms}")
    elif low:
        found.append(f"{having} {low:g} {rooms} {or_more}")
    if criteria.min_bathrooms:
        found.append(f"{having} {criteria.min_bathrooms:g} {baths} {or_more}")
    if criteria.min_price is not None:
        found.append(f"{least} {money(criteria.min_price, language)}")
    if criteria.max_price is not None:
        found.append(f"{most} {money(criteria.max_price, language)}")
    if criteria.amenities:
        items = [name(AMENITIES, item, language) for item in criteria.amenities]
        found.append(f"{having} {join(items, language)}")
    if criteria.pets:
        pet = {"dog": ("dogs", "cachorro", "perros"), "cat": ("cats", "gato", "gatos")}
        accepting = {"en": "accepting", "pt": "que aceita", "es": "que acepta"}[language]
        found.append(f"{accepting} {pet[criteria.pets][('en', 'pt', 'es').index(language)]}")
    return f" {', '.join(found)}" if found else ""


def _describe(report: SearchReport, language: Language) -> str:
    filters = describe_filters(report.criteria, language)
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
    return f"{text} {_TEXTS['not_checked'][language]}" if report.not_checked else text


def _read(deps: AgentDeps) -> SearchRequest | None:
    """Turn the message into a search, or return None when it is about something else."""
    text, state = plain(deps.message), deps.state
    found = parse_search(deps.message)
    remove = [filter_name for pattern, filter_name in _DROP if pattern.search(text)]
    if _CHEAPER.search(text) and "max_price" not in found:
        prices = [p.price for p in deps.results.values() if p.price]
        reference = deps.listing.price if deps.listing else min(prices, default=None)
        if reference:
            found["max_price"] = int(reference) - 1
        if deps.listing and not state.criteria.active():
            # The chat began at a listing: look for something like it, only cheaper.
            found = {"city": deps.listing.city, "state": deps.listing.state} | found
            if deps.listing.bedrooms is not None:
                rooms = int(deps.listing.bedrooms)
                found = {"min_bedrooms": rooms, "max_bedrooms": rooms} | found
    order = "largest" if _LARGEST.search(text) else "newest" if _NEWEST.search(text) else None
    if found or remove or order:
        start_over = bool(_START_OVER.search(text))
        return SearchRequest(**found, remove=remove, order=order, start_over=start_over)
    if _MORE.search(text) and state.result_ids:
        return SearchRequest(more=True)
    return None


async def answer_search(deps: AgentDeps) -> Outcome:
    """Search what the message asks for, or explain what can be asked."""
    language = deps.state.language
    request = _read(deps)
    if request is None:
        wants_visit = read_intent(deps.message) == "visit"
        return _TEXTS["choose_first" if wants_visit else "help"][language]
    arguments = request.model_dump(mode="json", exclude_defaults=True)
    with deps.trace.tool(deps.agent, "search_properties", arguments) as call:
        try:
            report = await run_search(deps, request)
        except (DataSourceError, ValueError) as error:
            call.result = str(error)
            return _TEXTS["failed"][language].format(reason=error)
        call.result = f"{report.total} found, {len(report.listings)} shown"
    return _describe(report, language)
