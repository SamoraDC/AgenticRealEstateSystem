"""Sentences the application writes without a model: welcome, visits, suggestions."""

from datetime import date, time

from app.models import Appointment, Property
from app.nlu import Language
from app.orchestration.state import AgentName, ConversationState, VisitDraft

from .formats import TYPES, clock, join, long_date, money, name, short_date

_WELCOME: dict[AgentName, dict[Language, str]] = {
    "search_agent": {
        "en": "Hi, I'm Alex. Tell me where you want to live, how much you want to pay and how "
        "many bedrooms you need, and I will look for options.",
        "pt": "Oi, eu sou o Alex. Me diga onde você quer morar, quanto quer pagar e de quantos "
        "quartos precisa, que eu procuro as opções.",
        "es": "Hola, soy Alex. Dime dónde quieres vivir, cuánto quieres pagar y cuántas "
        "habitaciones necesitas, y busco las opciones.",
    },
    "property_agent": {
        "en": "Hi, I'm Emma. This is {home}, for {price} a month. What would you like to know?",
        "pt": "Oi, eu sou a Emma. Este é {home}, por {price} ao mês. O que você quer saber?",
        "es": "Hola, soy Emma. Este es {home}, por {price} al mes. ¿Qué te gustaría saber?",
    },
    "scheduling_agent": {
        "en": "Hi, I'm Mike. Let's find a time for you to visit {home}. The next free days are "
        "{days}. Which day and time work for you?",
        "pt": "Oi, eu sou o Mike. Vamos achar um horário para você visitar {home}. Os próximos "
        "dias livres são {days}. Qual dia e hora ficam bons para você?",
        "es": "Hola, soy Mike. Busquemos un horario para que visites {home}. Los próximos días "
        "libres son {days}. ¿Qué día y hora te vienen bien?",
    },
}
_NO_PRICE: dict[Language, str] = {
    "en": "a price the listing does not inform",
    "pt": "um preço que o anúncio não informa",
    "es": "un precio que el anuncio no informa",
}

_ARTICLES: dict[Language, dict[bool, str]] = {  # keyed by "is the noun feminine?"
    "en": {False: "the", True: "the"},
    "pt": {False: "o", True: "a"},
    "es": {False: "el", True: "la"},
}
_FEMININE = {
    ("pt", "House"),
    ("pt", "Penthouse"),
    ("pt", "Manufactured"),
    ("es", "House"),
    ("es", "Townhouse"),
    ("es", "Manufactured"),
}
_HOME: dict[Language, str] = {"en": "home", "pt": "imóvel", "es": "inmueble"}


def home(listing: Property, language: Language) -> str:
    """Return "o apartamento em 5466 Indian Creek Dr"."""
    kind = listing.property_type
    noun = name(TYPES, kind, language) if kind in TYPES else _HOME[language]
    article = _ARTICLES[language][(language, kind) in _FEMININE]
    at = {"en": "at", "pt": "em", "es": "en"}[language]
    return f"{article} {noun} {at} {listing.address_line1}"


def welcome(
    agent: AgentName, language: Language, listing: Property | None, days: list[date]
) -> str:
    """Return the first message of a conversation."""
    if listing is None:
        return _WELCOME["search_agent"][language]
    price = money(listing.price, language) if listing.price else _NO_PRICE[language]
    return _WELCOME[agent][language].format(
        home=home(listing, language),
        price=price,
        days=join([short_date(day, language) for day in days], language),
    )


_VISIT_READY: dict[Language, str] = {
    "en": "The form is ready for {day} at {hour}, at {address}. Check it, fill in your contact "
    "details and send the request. The visit is confirmed only when the listing office replies.",
    "pt": "O formulário está pronto para {day}, às {hour}, em {address}. Confira, preencha seus "
    "contatos e envie o pedido. A visita só fica confirmada quando a imobiliária responder.",
    "es": "El formulario está listo para el {day} a las {hour}, en {address}. Revísalo, completa "
    "tus datos de contacto y envía la solicitud. La visita solo queda confirmada cuando la "
    "inmobiliaria responda.",
}


def visit_ready(draft: VisitDraft, listing: Property, language: Language) -> str:
    """Tell the customer that the form is waiting to be sent."""
    return _VISIT_READY[language].format(
        day=long_date(draft.day, language),
        hour=clock(draft.at, language),
        address=listing.address_line1,
    )


_VISIT_SENT: dict[Language, str] = {
    "en": "Your request was sent: {day} at {hour}, at {address}. It waits for the listing office "
    "to confirm it. You can see it or cancel it on the My visits page.",
    "pt": "Seu pedido foi enviado: {day}, às {hour}, em {address}. Ele aguarda a confirmação da "
    "imobiliária. Você pode acompanhar ou cancelar na página Minhas visitas.",
    "es": "Tu solicitud fue enviada: {day} a las {hour}, en {address}. Espera la confirmación de "
    "la inmobiliaria. Puedes verla o cancelarla en la página Mis visitas.",
}


def visit_sent(visit: Appointment, language: Language) -> str:
    """Tell the customer what happens after the form."""
    return _VISIT_SENT[language].format(
        day=long_date(visit.scheduled_date, language),
        hour=clock(time.fromisoformat(visit.scheduled_time), language),
        address=visit.property_address.split(",")[0],
    )


_SUGGESTIONS: dict[str, dict[Language, list[str]]] = {
    "start": {
        "en": [
            "2 bedrooms in Brickell up to $6,000",
            "Studios in Wynwood",
            "Houses in Coral Gables with a pool",
        ],
        "pt": [
            "2 quartos em Brickell até US$ 6.000",
            "Studios em Wynwood",
            "Casas em Coral Gables com piscina",
        ],
        "es": [
            "2 habitaciones en Brickell hasta US$ 6.000",
            "Estudios en Wynwood",
            "Casas en Coral Gables con piscina",
        ],
    },
    "results": {
        "en": ["Tell me about option 1", "Show more options", "Only with a pool"],
        "pt": ["Fale mais sobre a opção 1", "Mostrar mais opções", "Só com piscina"],
        "es": ["Háblame de la opción 1", "Mostrar más opciones", "Solo con piscina"],
    },
    "requested": {
        "en": ["When is my visit?", "Show me other listings"],
        "pt": ["Quando é minha visita?", "Quero ver outros imóveis"],
        "es": ["¿Cuándo es mi visita?", "Quiero ver otros inmuebles"],
    },
    "listing": {
        "en": ["Is the rent fair?", "Are pets allowed?", "I want to schedule a visit"],
        "pt": ["O preço está justo?", "Aceita animais?", "Quero agendar uma visita"],
        "es": ["¿El precio es justo?", "¿Aceptan mascotas?", "Quiero agendar una visita"],
    },
}
_SLOT: dict[Language, str] = {"en": "{day} at {hour}", "pt": "{day} às {hour}", "es": "{day} a las {hour}"}  # fmt: skip


def suggestions(
    state: ConversationState, free: list[tuple[date, time]], *, requested: bool = False
) -> list[str]:
    """Return messages that make sense now, ready to be sent with one click."""
    language = state.language
    asked = next((m.content for m in reversed(state.dialogue) if m.role == "user"), None)
    if state.active_agent == "scheduling_agent" and state.selected_id:
        if state.visit_draft:
            return []  # the form is the next step
        if requested:
            return [text for text in _SUGGESTIONS["requested"][language] if text != asked]
        return [
            _SLOT[language].format(day=long_date(day, language), hour=clock(at, language))
            for day, at in free
        ]
    if state.active_agent == "property_agent" and state.selected_id:
        return [text for text in _SUGGESTIONS["listing"][language] if text != asked]
    if state.result_ids:
        options = _SUGGESTIONS["results"][language]
        if len(state.result_ids) >= state.total_found:
            options = [options[0], options[2]]
        if "pool" in state.criteria.amenities:
            options = options[:-1]
        return options
    return _SUGGESTIONS["start"][language]
