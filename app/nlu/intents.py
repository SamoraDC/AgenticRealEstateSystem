"""High precision intents. When a sentence is not clear, the answer is ``None``.

The router acts on these without asking a model, so a wrong guess costs more than a missed one.
"""

import re
from typing import Literal

from .language import COUNTED, plain
from .search_terms import only_filters

Intent = Literal["search", "listing", "visit"]

_VISIT = [
    # pt
    r"\b(?:agendar|marcar|reservar|remarcar)\b.{0,25}\b(?:visita|horario|tour)",
    r"\b(?:quero|queria|gostaria de|posso|podemos|da pra|da para|gostaria)\s+(?:de\s+)?(?:visitar|ver pessoalmente|conhecer(?! (?:melhor|mais|sobre|outr\w+|o bairro|a regiao)))\b",
    r"\bquando (?:posso|podemos|da para|da pra) (?:visitar|conhecer|ir)\b",
    r"\bhorarios?\b.{0,20}\b(?:visita|disponiveis)",
    # en
    r"\b(?:schedule|book|arrange|set up)\b.{0,25}\b(?:visit|tour|viewing|showing|appointment)",
    r"\b(?:want|like|love) to (?:visit|tour|see it in person)\b",
    r"\bwhen can (?:i|we) (?:visit|tour|see it)\b",
    # es
    r"\b(?:agendar|programar|concertar|reservar)\b.{0,25}\b(?:visita|cita|tour)",
    r"\b(?:quiero|quisiera|puedo|podemos|me gustaria)\s+(?:visitar|conocer(?! (?:mejor|mas|otr\w+|el barrio|la zona)))(?:lo|la)?\b",
    r"\bcuando (?:puedo|podemos) (?:visitar|conocer|ir)",
    # A visit already requested
    r"\b(?:cancel\w*|desmarc\w+|mudar|change|cambiar)\b.{0,20}\b(?:visitas?|visits?|appointment|cita)\b",
    r"\b(?:quando|when|cuando|cade|status)\b.{0,20}\b(?:minha|my|mi) (?:visita|visit|appointment|cita)\b",
]

_LOOKING_FOR_HOMES = [
    # pt
    r"\b(?:procur\w+|busc\w+|encontr\w+|quero|preciso de|mostr\w+|tem)\b.{0,30}\b(?:outr[oa]s?|apartamentos?|aptos?|casas?|studios?|estudios?|lofts?|imoveis|condos?|coberturas?)\b.{0,60}\b(?:em|no|na|ate|com|por|mais barat\w+|diferentes?)\b",
    # en
    r"\b(?:find|search|looking|show me|i need|i want)\b.{0,30}\b(?:apartments?|houses?|condos?|studios?|lofts?|homes?|places?|listings?|penthouses?)\b.{0,60}\b(?:in|under|with|for|near|below|up to)\b",
    # es
    r"\b(?:busco|buscar|encontrar|quiero|necesito|muestrame)\b.{0,30}\b(?:otr[oa]s?|apartamentos?|departamentos?|casas?|estudios?|lofts?|pisos?|inmuebles)\b.{0,60}\b(?:en|hasta|con|por|mas barat\w+)\b",
]
# "Is there a balcony in the apartment?" is about one home. It does not look for others.
_ONE_HOME = re.compile(
    r"\b(?:o|do|da|no|na|ao|d?ess[ea]|d?est[ea]|ness[ea]|nest[ea]|the|this|that|el|la|del|al|es[ea])"
    r" (?:apartamento|apto|apartment|departamento|piso|casa|house|home|place|studio|estudio|loft|"
    r"imovel|inmueble|property|listing|condo|penthouse|cobertura)\b"
    r"|\ba (?:casa|cobertura)\b"  # in English, "a condo" is any condo
)
# "Is it more expensive than other listings?" compares. It does not ask to see them.
_NOT_COMPARED = r"(?<!que )(?<!com )(?<!con )(?<!d[aoe]s )(?<!a )(?<!to )(?<!than )(?<!with )"
_NEW_SEARCH = [
    rf"\b(?:nova busca|outra busca|{_NOT_COMPARED}(?:outros imoveis|outras opcoes)|opcoes mais baratas|algo mais barato)\b",
    rf"\b(?:new search|{_NOT_COMPARED}other (?:listings|options)|something cheaper|cheaper options)\b",
    rf"\b(?:nueva busqueda|otra busqueda|{_NOT_COMPARED}(?:otros inmuebles|otras opciones)|algo mas barato)\b",
    r"\b(?:outr[oa]s?|algo|algum\w*|mais|otr[oa]s?|hay|mas) (?:\w+ )?(?:parecid[oa]s?|semelhantes?|similar(?:es)?)\b",
    r"\b(?:anything|something|another|others?|more|any) (?:\w+ )?(?:similar|like (?:this|it|that))\b",
]

_NOUN = r"(?:opcao|opcion|option|numero|number|resultado|result|imovel|inmueble|listing|property|apartamento|apartment|casa|house)"
_NUMBERED = re.compile(
    rf"#\s*(\d{{1,2}})\b|\b{_NOUN}\s*(?:n\w?\.?\s*)?#?(\d{{1,2}})\b(?!{COUNTED}|[.,/:]\d)"
)
# The first floor, the first month and the first payment are not the first listing.
_LISTING = (
    r"\b(?!\s+(?:andar|pavimento|piso|planta|nivel|mes|dia|semana|semestre|ano|quarto|cuarto|"
    r"banheiro|bano|aluguel|alquiler|pagamento|pago|parcela|contrato|deposito|visita|vez|passo|paso|"
    r"horario|hora|lugar|momento|morador|dono|dueno|ao|al)\b)"
)
_ORDINALS = [
    (rf"\b(?:o|a|do|da|no|na) primeir[oa]{_LISTING}|\bprimeir[oa] (?:opcao|imovel|casa|apartamento)\b|\bfirst (?:one|option|listing)\b|\bthe first (?:apartment|house)\b|\b(?:el|la|del) primer[oa]?{_LISTING}|\bprimera? opcion\b", 1),
    # "A segunda" alone may be Monday, so it needs a verb that takes a listing before it
    (rf"\b(?:o|do|el|del) segundo{_LISTING}|\bsegund[oa] (?:opcao|imovel|casa|apartamento|opcion|inmueble)\b|\b(?:visitar|ver|conhecer|sobre|quero|prefiro) a segunda{_LISTING}(?!-)|\bsecond (?:one|option|listing)\b|\bthe second (?:apartment|house)\b", 2),
    (rf"\b(?:o|a|do|da|el|la|del) terce(?:ir[oa]|r[oa]?){_LISTING}|\bterceir[oa] (?:opcao|imovel|casa|apartamento)\b|\bthird (?:one|option|listing)\b|\bthe third (?:apartment|house)\b", 3),
]  # fmt: skip


def result_reference(message: str) -> int | None:
    """Return the number in "option 2", "#3" or "the first one"."""
    text = plain(message)
    if match := _NUMBERED.search(text):
        return int(match[1] or match[2])
    for pattern, number in _ORDINALS:
        if re.search(pattern, text):
            return number
    return None


# "I don't want to visit yet" is not a request to visit.
_NEGATION = re.compile(
    r"\b(?:nao|nunca|sem|not|don'?t|doesn'?t|never|without|no (?:quiero|quisiera|puedo))\b"
)


def read_intent(message: str) -> Intent | None:
    """Return what the customer wants, only when the sentence leaves no doubt."""
    text = plain(message)
    if _NEGATION.search(text):
        return None
    if any(re.search(pattern, text) for pattern in _VISIT):
        return "visit"
    looking = any(re.search(p, text) for p in _LOOKING_FOR_HOMES) or only_filters(message)
    if (looking and not _ONE_HOME.search(text)) or any(re.search(p, text) for p in _NEW_SEARCH):
        return "search"
    if result_reference(message) is not None:
        return "listing"
    return None
