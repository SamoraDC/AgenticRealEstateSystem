"""High precision intents. When a sentence is not clear, the answer is ``None``.

The router acts on these without asking a model, so a wrong guess costs more than a missed one.
"""

import re
from typing import Literal

from .language import plain

Intent = Literal["search", "listing", "visit"]

_VISIT = [
    # pt
    r"\b(?:agendar|marcar|reservar|remarcar)\b.{0,25}\b(?:visita|horario|tour)",
    r"\b(?:quero|queria|gostaria de|posso|podemos|da pra|da para|gostaria)\s+(?:de\s+)?(?:visitar|conhecer|ver pessoalmente)\b",
    r"\bquando (?:posso|podemos|da para|da pra) (?:visitar|conhecer|ir)\b",
    r"\bhorarios?\b.{0,20}\b(?:visita|disponiveis)",
    # en
    r"\b(?:schedule|book|arrange|set up)\b.{0,25}\b(?:visit|tour|viewing|showing|appointment)",
    r"\b(?:want|like|love) to (?:visit|tour|see it in person)\b",
    r"\bwhen can (?:i|we) (?:visit|tour|see it)\b",
    # es
    r"\b(?:agendar|programar|concertar|reservar)\b.{0,25}\b(?:visita|cita|tour)",
    r"\b(?:quiero|quisiera|puedo|podemos|me gustaria)\s+(?:visitar|conocer)(?:lo|la)?\b",
    r"\bcuando (?:puedo|podemos) (?:visitar|conocer|ir)",
    # A visit already requested
    r"\b(?:cancel\w*|desmarc\w+|mudar|change|cambiar)\b.{0,20}\b(?:visitas?|visits?|appointment|cita)\b",
    r"\b(?:quando|when|cuando|cade|status)\b.{0,20}\b(?:minha|my|mi) (?:visita|visit|appointment|cita)\b",
]

_NEW_SEARCH = [
    # pt
    r"\b(?:procur\w+|busc\w+|encontr\w+|quero|preciso de|mostr\w+|tem)\b.{0,30}\b(?:outr[oa]s?|apartamentos?|aptos?|casas?|studios?|estudios?|lofts?|imoveis|condos?|coberturas?)\b.{0,60}\b(?:em|no|na|ate|com|por|mais barat\w+|diferentes?)\b",
    r"\b(?:nova busca|outra busca|outros imoveis|outras opcoes|opcoes mais baratas|algo mais barato)\b",
    # en
    r"\b(?:find|search|looking|show me|i need|i want)\b.{0,30}\b(?:apartments?|houses?|condos?|studios?|lofts?|homes?|places?|listings?|penthouses?)\b.{0,60}\b(?:in|under|with|for|near|below|up to)\b",
    r"\b(?:new search|other listings|other options|something cheaper|cheaper options)\b",
    # es
    r"\b(?:busco|buscar|encontrar|quiero|necesito|muestrame)\b.{0,30}\b(?:otr[oa]s?|apartamentos?|departamentos?|casas?|estudios?|lofts?|pisos?|inmuebles)\b.{0,60}\b(?:en|hasta|con|por|mas barat\w+)\b",
    r"\b(?:nueva busqueda|otra busqueda|otros inmuebles|otras opciones|algo mas barato)\b",
]

_NOUN = r"(?:opcao|opcion|option|numero|number|resultado|result|imovel|inmueble|listing|property|apartamento|apartment|casa|house)"
_ORDINALS = [
    (r"\b(?:o|a|do|da|no|na) primeir[oa]\b|\bprimeir[oa] (?:opcao|imovel|casa|apartamento)\b|\bfirst (?:one|option|listing)\b|\bthe first (?:apartment|house)\b|\b(?:el|la|del) primer[oa]\b|\bprimera? opcion\b", 1),
    (r"\bo segundo\b|\bdo segundo\b|\bsegund[oa] (?:opcao|imovel|casa|apartamento|opcion|inmueble)\b|\bsecond (?:one|option|listing)\b|\bthe second (?:apartment|house)\b|\b(?:el|del) segundo\b", 2),
    (r"\b(?:o|a|do|da) terceir[oa]\b|\bterceir[oa] (?:opcao|imovel|casa|apartamento)\b|\bthird (?:one|option|listing)\b|\bthe third (?:apartment|house)\b|\b(?:el|la|del) tercer[oa]?\b", 3),
]  # fmt: skip


def result_reference(message: str) -> int | None:
    """Return the number in "option 2", "#3" or "the first one"."""
    text = plain(message)
    if match := re.search(rf"#\s*(\d{{1,2}})\b|\b{_NOUN}\s*(?:n\w?\.?\s*)?#?(\d{{1,2}})\b", text):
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
    if any(re.search(pattern, text) for pattern in _NEW_SEARCH):
        return "search"
    if result_reference(message) is not None:
        return "listing"
    return None
