"""Emma without a model: finds the subject of the question and reads the listing."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from statistics import median

from app.agents.base import Outcome
from app.agents.deps import AgentDeps
from app.models import Property
from app.nlu import Language, plain, result_reference
from app.nlu.search_terms import AMENITY_WORDS
from app.texts.formats import (
    AMENITIES,
    UTILITIES,
    area,
    join,
    long_date,
    money,
    name,
    number,
)
from app.texts.replies import home

from .gaps import TOPICS


class Gap(str):
    """The name of something the listing does not say. It is not a sentence yet."""


@dataclass(frozen=True)
class Question:
    """What the customer asked, and the listing that has the answer."""

    text: str
    listing: Property
    similar: list[Property]
    today: date
    language: Language

    def say(self, en: str, pt: str, es: str, **values: object) -> str:
        """Choose the sentence in the language of the customer."""
        return {"en": en, "pt": pt, "es": es}[self.language].format(**values)

    def missing(self, en: str, pt: str, es: str) -> Gap:
        """Name something the listing does not say."""
        return Gap(self.say(en, pt, es))

    def quote(self, words: str) -> str | None:
        """Return the sentence of the advertiser that has one of the words."""
        for sentence in re.split(r"(?<=[.!?])\s+", self.listing.description or ""):
            if words and re.search(rf"\b(?:{words})\b", plain(sentence)):
                return self.say(
                    'The listing says: "{sentence}"',
                    'O anúncio diz: "{sentence}"',
                    'El anuncio dice: "{sentence}"',
                    sentence=sentence,
                )
        return None

    def money(self, value: float) -> str:
        """Write an amount as people of this language do."""
        return money(value, self.language)


def _rent(q: Question) -> str:
    if q.listing.price is None:
        return q.missing("the rent", "o aluguel", "el alquiler")
    return q.say(
        "The rent is {rent} a month.",
        "O aluguel é de {rent} por mês.",
        "El alquiler es de {rent} al mes.",
        rent=q.money(q.listing.price),
    )


def _fair_price(q: Question) -> str:
    rents = [other.price for other in q.similar if other.price is not None]
    if q.listing.price is None or len(rents) < 3:
        return q.say(
            "There are not enough similar listings to compare the rent.",
            "Não há anúncios parecidos o suficiente para comparar o aluguel.",
            "No hay suficientes anuncios parecidos para comparar el alquiler.",
        )
    middle = median(rents)
    if q.listing.price < middle * 0.95:
        position = q.say("below the", "abaixo da", "por debajo de la")
    elif q.listing.price > middle * 1.05:
        position = q.say("above the", "acima da", "por encima de la")
    else:
        position = q.say("close to the", "perto da", "cerca de la")
    return q.say(
        "At {rent} a month it is {position} median of {median} for {count} other listings with "
        "the same type and bedrooms in {city}.",
        "Por {rent} ao mês, fica {position} mediana de {median} de outros {count} anúncios com o "
        "mesmo tipo e número de quartos em {city}.",
        "Por {rent} al mes, está {position} mediana de {median} de otros {count} anuncios del "
        "mismo tipo y número de habitaciones en {city}.",
        rent=q.money(q.listing.price),
        position=position,
        median=q.money(middle),
        count=len(rents),
        city=q.listing.city,
    )


def _rooms(q: Question) -> str:
    beds, baths = q.listing.bedrooms, q.listing.bathrooms
    if beds is None or baths is None:
        return q.missing("the number of rooms", "o número de cômodos", "el número de ambientes")
    if q.language == "en":
        bathrooms = f"{baths:g} bathroom" + ("" if baths == 1 else "s")
        bedrooms = f"{beds:g} bedroom" + ("" if beds == 1 else "s")
    elif q.language == "pt":
        bathrooms = f"{baths:g} banheiro" + ("" if baths == 1 else "s")
        bedrooms = f"{beds:g} quarto" + ("" if beds == 1 else "s")
    else:
        bathrooms = f"{baths:g} baño" + ("" if baths == 1 else "s")
        bedrooms = f"{beds:g} " + ("habitación" if beds == 1 else "habitaciones")
    if beds == 0:
        return q.say(
            "It is a studio, with {baths}.",
            "É um studio, com {baths}.",
            "Es un estudio, con {baths}.",
            baths=bathrooms,
        )
    return q.say(
        "It has {beds} and {baths}.",
        "Tem {beds} e {baths}.",
        "Tiene {beds} y {baths}.",
        beds=bedrooms,
        baths=bathrooms,
    )


def _size(q: Question) -> str:
    feet = q.listing.square_footage
    if not feet:
        return q.missing("the size", "o tamanho", "el tamaño")
    return q.say(
        "It has {feet} sq ft, about {metres}.",
        "Tem {feet} pés quadrados, cerca de {metres}.",
        "Tiene {feet} pies cuadrados, unos {metres}.",
        feet=number(feet, q.language),
        metres=area(feet, "pt") if q.language == "en" else area(feet, q.language),
    )


_PETS = {
    "no_pets": (
        "No, pets are not allowed.",
        "Não, animais não são aceitos.",
        "No, no se aceptan mascotas.",
    ),
    "dogs_allowed": (
        "Dogs are allowed. The listing does not mention cats.",
        "Aceita cachorros. O anúncio não menciona gatos.",
        "Acepta perros. El anuncio no menciona gatos.",
    ),
    "cats_allowed": (
        "Cats are allowed. The listing does not mention dogs.",
        "Aceita gatos. O anúncio não menciona cachorros.",
        "Acepta gatos. El anuncio no menciona perros.",
    ),
    "dogs_and_cats_allowed": (
        "Yes, dogs and cats are allowed.",
        "Sim, aceita cachorros e gatos.",
        "Sí, acepta perros y gatos.",
    ),
    "small_pets_allowed": (
        "Small pets are allowed. The size limit is not in the listing.",
        "Aceita animais pequenos. O limite de tamanho não está no anúncio.",
        "Acepta mascotas pequeñas. El límite de tamaño no está en el anuncio.",
    ),
}


def _pets(q: Question) -> str:
    if q.listing.pet_policy not in _PETS:
        return q.missing("the pet rules", "as regras sobre animais", "las reglas sobre mascotas")
    return q.say(*_PETS[q.listing.pet_policy])


def _amenities(q: Question) -> str:
    if q.listing.amenities is None:
        return q.missing("the amenities", "as comodidades", "las comodidades")

    def names(items: list[str]) -> str:
        return join([name(AMENITIES, item, q.language) for item in items], q.language)

    asked = [item for words, item in AMENITY_WORDS if re.search(rf"\b(?:{words})\b", q.text)]
    if not asked:
        items = names(q.listing.amenities)
        return q.say("It has {items}.", "Tem {items}.", "Tiene {items}.", items=items)
    present = names([item for item in asked if item in q.listing.amenities])
    absent = names([item for item in asked if item not in q.listing.amenities])
    sentences = []
    if present:
        sentences.append(
            q.say(
                "Yes, the listing mentions {items}.",
                "Sim, tem {items}.",
                "Sí, tiene {items}.",
                items=present,
            )
        )
    if absent:
        sentences.append(
            q.say(
                "The listing does not mention {items}.",
                "O anúncio não menciona {items}.",
                "El anuncio no menciona {items}.",
                items=absent,
            )
        )
    return " ".join(sentences)


def _utilities(q: Question) -> str:
    included = q.listing.utilities_included
    if included is None:
        return q.missing(
            "which utilities are included",
            "quais contas estão incluídas",
            "qué servicios están incluidos",
        )
    if not included:
        return q.say(
            "No utilities are included in the rent.",
            "Nenhuma conta está incluída no aluguel.",
            "Ningún servicio está incluido en el alquiler.",
        )
    return q.say(
        "The rent includes {items}.",
        "O aluguel inclui {items}.",
        "El alquiler incluye {items}.",
        items=join([name(UTILITIES, item, q.language) for item in included], q.language),
    )


def _availability(q: Question) -> str:
    day = q.listing.available_from
    if day is None:
        return q.missing(
            "when it is available", "quando fica disponível", "cuándo estará disponible"
        )
    if day <= q.today:
        return q.say(
            "It is available now.", "Está disponível agora.", "Está disponible ahora mismo."
        )
    return q.say(
        "It will be available on {day}.",
        "Fica disponível em {day}.",
        "Estará disponible el {day}.",
        day=long_date(day, q.language),
    )


def _lease(q: Question) -> str:
    if not q.listing.lease_months:
        return q.missing("the lease length", "o prazo do contrato", "la duración del contrato")
    return q.say(
        "The lease is for {months} months.",
        "O contrato é de {months} meses.",
        "El contrato es de {months} meses.",
        months=q.listing.lease_months,
    )


def _address(q: Question) -> str:
    where = q.listing.formatted_address
    return q.say("It is at {where}.", "Fica em {where}.", "Está en {where}.", where=where)


def _contact(q: Question) -> str:
    office = q.listing.listing_office or q.listing.listing_agent
    details = [d for d in (office.name, office.phone, office.email) if d] if office else []
    if not details:  # there is no office to confirm anything with
        return q.say(
            "The listing has no contact. You can request a visit here.",
            "O anúncio não traz contato. Dá para pedir uma visita por aqui.",
            "El anuncio no trae contacto. Puedes pedir una visita por aquí.",
        )
    return q.say(
        "The contact in the listing is {who}.",
        "O contato do anúncio é {who}.",
        "El contacto del anuncio es {who}.",
        who=", ".join(details),
    )


def _distance(q: Question) -> str:
    if "beach_access" in (q.listing.amenities or []) and re.search(r"praia|playa|beach", q.text):
        return q.say(
            "Yes, the listing mentions beach access.",
            "Sim, tem acesso à praia.",
            "Sí, tiene acceso a la playa.",
        )
    return q.quote(r"transportation|walking distance|waterfront|in the heart") or q.say(
        "The listing does not say distances. The address is {where}, so a map can tell.",
        "O anúncio não informa distâncias. O endereço é {where}, então dá para conferir no mapa.",
        "El anuncio no informa distancias. La dirección es {where}, así que un mapa lo aclara.",
        where=q.listing.formatted_address,
    )


def _age(q: Question) -> str:
    if not q.listing.year_built:
        return q.missing("when it was built", "o ano de construção", "el año de construcción")
    return q.say(
        "It was built in {year}.",
        "Foi construído em {year}.",
        "Fue construido en {year}.",
        year=q.listing.year_built,
    )


def _photos(q: Question) -> str:
    return q.say(
        "This listing has no photos. A visit is the best way to see the home.",
        "Este anúncio não tem fotos. A visita é o melhor jeito de conhecer o imóvel.",
        "Este anuncio no tiene fotos. La visita es la mejor forma de conocer el inmueble.",
    )


def _children(q: Question) -> str:
    return q.say(
        "US fair housing rules, with few exceptions, do not let a landlord refuse families with "
        "children.",
        "As regras de moradia justa dos EUA, com poucas exceções, não deixam recusar famílias com "
        "crianças.",
        "Las reglas de vivienda justa de EE. UU., con pocas excepciones, no permiten rechazar a "
        "familias con niños.",
    )


def _neighborhood(q: Question) -> str:
    return q.say(
        "I cannot assess safety, schools or who lives in the area, because US fair housing rules "
        "do not allow it. The city publishes data about this.",
        "Não posso avaliar segurança, escolas nem quem mora na região, porque as regras de moradia "
        "justa dos EUA não permitem. A cidade publica dados sobre isso.",
        "No puedo evaluar seguridad, escuelas ni quién vive en la zona, porque las reglas de "
        "vivienda justa de EE. UU. no lo permiten. La ciudad publica datos sobre eso.",
    )


# "How much is it?" is about the rent, unless the message names something else that costs money.
_RENT = r"aluguel|rent|alquiler|mensalidade|por mes|total"
_WITH_FEES = r"(?:com|with|con) (?:o |the |el )?(?:condominio|taxas|fees|gastos)"
_HOW_MUCH = (
    r"preco|custa|valor|quanto (?:e|fica|sai)|price|cost|how much|precio|cuesta|cuanto (?:es|sale)"
)
_SUBJECTS: list[tuple[str, Callable[[Question], str]]] = [
    (
        r"seguranca|segur[oa]|crimes?|criminalidad\w*|violen\w+|perigos\w+|escolas?|vizinhanca|"
        r"safe|safety|dangerous|schools?|neighbors|seguridad|escuelas?|vecinos|peligros\w+",
        _neighborhood,
    ),
    (
        r"(?:aceit|permit|acept|allow|accept|welcome)\w*\b.{0,20}\b(?:criancas?|filhos?|bebes?|"
        r"kids?|child(?:ren)?|babies|ninos?|hijos?)|(?:kids|children|babies) (?:are )?(?:ok|allowed)",
        _children,
    ),
    (
        r"justo|vale a pena|caro|barato|mediana|fair|worth|expensive|good deal|vale la pena",
        _fair_price,
    ),
    (f"{_RENT}|{_HOW_MUCH}", _rent),
    (r"animais|animal|cachorros?|gatos?|pets?|dogs?|cats?|mascotas?|perros?", _pets),
    (
        r"quartos?|banheiros?|dormitorios?|suites?|bedrooms?|bathrooms?|habitacion\w*|banos?",
        _rooms,
    ),
    (
        r"tamanho|metros?(?= quadrados)|metragem|m2|size|square|sq|how big|tamano|superficie|"
        r"pes quadrados",
        _size,
    ),
    (
        r"inclu\w+|contas?|agua|gas|luz|energia|internet|utilities|water|electricity|servicios",
        _utilities,
    ),
    (
        r"dispon\w+|available|availability|mudanca|move in|moving|"
        r"mudar(?:me|nos)?(?! (?:a|o|as|os|de|algo)\b)",
        _availability,
    ),
    (r"contrato|prazo|meses|lease|months?|plazo", _lease),
    (r"endereco|onde|localizacao|address|where|location|direccion|donde|ubicacion", _address),
    (
        r"perto|longe|near\w*|close to|far|cerca de(?:l| la| los| las)|lejos|distanc\w+|a pe|"
        r"walk\w*|metro|onibus|bus|autobus|train|trem|tren|transporte|transit|praia|playa|"
        r"(?:the|to) beach|super(?:mercado|market)|aeroporto|airport|aeropuerto|restaurants?|"
        r"restaurantes?|hospital|shopping|centro",
        _distance,
    ),
    (
        r"contat?[ct]o|telefone|email|corretor\w*|imobiliaria|contact|phone|agent|landlord|"
        r"owner|inmobiliaria|dono|dueno|propriet\w+|propietari\w+|who listed|who(?: is|'s) renting|"
        r"quem (?:esta )?(?:anunci|public|alug)\w+|quien (?:lo |la )?(?:anunci|public|alquil)\w+",
        _contact,
    ),
    (
        r"construid[oa]|construcao|built|how (?:old|new)|idade|antig[ua]o?|antiguedad|"
        r"construccion",
        _age,
    ),
    (r"fotos?|photos?|pictures?|imagens|imagenes|videos?", _photos),
    (
        "|".join(
            [r"comodidades?|lazer|amenit\w+|features", *(words for words, _ in AMENITY_WORDS)]
        ),
        _amenities,
    ),
]
_ABOUT = re.compile(
    r"\b(?:fale|fala|conte|conta|detalh\w+|mais (?:sobre|informac\w+)|saber mais|resum\w+|"
    r"descr\w+|tell me|more about|details?|summary|info\w*|hablame|cuentame|detalles?|"
    r"mas (?:sobre|informacion)|saber mas)\b"
)


def _asks(words: str, text: str) -> bool:
    return bool(re.search(rf"\b(?:{words})\b", text))


def about_listing(message: str) -> bool:
    """Tell whether a message asks something about a home."""
    text, subjects = plain(message), [words for words, _ in _SUBJECTS]
    return any(_asks(words, text) for words in [*(topic.words for topic in TOPICS), *subjects])


def _compose(q: Question, answers: list[str]) -> str:
    """Join the answers, with everything the listing does not say in one sentence at the end."""
    said = [answer for answer in answers if not isinstance(answer, Gap)]
    if gaps := [answer for answer in answers if isinstance(answer, Gap)]:
        said.append(
            q.say(
                "The listing does not mention {gaps}. The listing office can confirm it.",
                "O anúncio não informa {gaps}. A imobiliária pode confirmar.",
                "El anuncio no informa {gaps}. La inmobiliaria puede confirmarlo.",
                gaps=join(gaps, q.language),
            )
        )
    return " ".join(said)


def _answers(q: Question) -> list[str]:
    """Answer up to three subjects of the message, and name what nobody can answer."""
    text, missing, other_price = q.text, [], False
    for topic in TOPICS:
        # The words leave the text: "seguro fiança" is not about safety, nor "luz natural" a bill.
        text, found = re.subn(rf"\b(?:{topic.words})(?!\w)", " ", text)
        if found:
            missing.append(q.quote(topic.quote) or q.missing(topic.en, topic.pt, topic.es))
            other_price = other_price or topic.money
    asked = [answer for words, answer in _SUBJECTS if _asks(words, text)]
    rent_named = _asks(_RENT, text) or _asks(_WITH_FEES, q.text)
    if _rent in asked and (_fair_price in asked or (other_price and not rent_named)):
        asked.remove(_rent)
    return [answer(q) for answer in asked[:3]] + missing[:3]


async def answer_property(deps: AgentDeps) -> Outcome:
    """Answer with what the listing says, or say that the question was not understood."""
    language, listing = deps.state.language, deps.listing
    if listing is None:
        return {
            "en": "This listing is no longer available. Shall we look for another one?",
            "pt": "Este anúncio não está mais disponível. Vamos procurar outro?",
            "es": "Este anuncio ya no está disponible. ¿Buscamos otro?",
        }[language]
    today = deps.visits.now(listing).date()
    question = Question(plain(deps.message), listing, deps.similar, today, language)
    if answers := _answers(question):
        return _compose(question, answers)
    if not (_ABOUT.search(question.text) or result_reference(deps.message)):
        return question.say(
            "I did not understand the question. I can tell you about the rent, pets, amenities, "
            "what is included, the lease or a visit.",
            "Não entendi a pergunta. Posso falar sobre aluguel, animais, comodidades, contas "
            "incluídas, contrato ou visita.",
            "No entendí la pregunta. Puedo hablarte del alquiler, mascotas, comodidades, "
            "servicios incluidos, contrato o visita.",
        )
    summary = _compose(question, [answer(question) for answer in (_rent, _rooms, _size)])
    return question.say(
        "About {home}: {summary} Ask me about pets, amenities, what is included, the lease or a "
        "visit.",
        "Sobre {home}: {summary} Pode perguntar sobre animais, comodidades, contas incluídas, "
        "contrato ou visita.",
        "Sobre {home}: {summary} Pregúntame por mascotas, comodidades, servicios incluidos, "
        "contrato o visita.",
        home=home(listing, language),
        summary=summary[0].lower() + summary[1:],
    )
