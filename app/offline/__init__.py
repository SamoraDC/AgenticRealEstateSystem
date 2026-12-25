"""Answers written by rules, for when no model can answer.

They use the same state, tools and transfers as the models. Without any key the application still
searches, explains listings and prepares visits, only with less freedom in the conversation.
"""

import re
from collections.abc import Awaitable, Callable

from app.agents.base import Outcome
from app.agents.deps import AgentDeps
from app.nlu import plain
from app.orchestration.state import AgentName
from app.texts.formats import Text

from .property import answer_property
from .scheduling import answer_scheduling
from .search import answer_search

_ANSWERS: dict[AgentName, Callable[[AgentDeps], Awaitable[Outcome]]] = {
    "search_agent": answer_search,
    "property_agent": answer_property,
    "scheduling_agent": answer_scheduling,
}


_HELLO = re.compile(
    r"(?:(?:oi+|ola|opa|bom dia|boa (?:tarde|noite)|tudo b[eo]m|como vai|hi|hello|hey|"
    r"good (?:morning|afternoon|evening)|how are you|hola|buen(?:os|as)? (?:dias?|tardes|noches)|"
    r"que tal|como estas|alex|emma|mike)[\s,!?.]*)+"
)
_HI: dict[AgentName, Text] = {
    "search_agent": {
        "en": "Hello! Tell me the area, the rent and how many bedrooms you want.",
        "pt": "Olá! Me diga a região, o aluguel e quantos quartos você quer.",
        "es": "¡Hola! Dime la zona, el alquiler y cuántas habitaciones quieres.",
    },
    "property_agent": {
        "en": "Hello! What would you like to know about this home?",
        "pt": "Olá! O que você quer saber sobre este imóvel?",
        "es": "¡Hola! ¿Qué quieres saber de este inmueble?",
    },
    "scheduling_agent": {
        "en": "Hello! Which day and time work for your visit?",
        "pt": "Olá! Qual dia e hora ficam bons para a visita?",
        "es": "¡Hola! ¿Qué día y hora te vienen bien para la visita?",
    },
}
_THANKS = re.compile(
    r"(?:muito |ok,? |tudo bem,? |perfeito,? |nao,? |no,? |thank |many |muchas )*"
    r"(?:obrigad[oa]|valeu|thanks?|thank you|you|gracias|ok|perfeito|perfecto|great|bye|tchau|adios)"
    r"(?: (?:so much|a lot|very much|mesmo|demais))?[\s!.]*"
)
_WELCOME: Text = {
    "en": "You're welcome! I'm here if you need anything else.",
    "pt": "De nada! Se precisar de mais alguma coisa, é só chamar.",
    "es": "¡De nada! Si necesitas algo más, aquí estoy.",
}


async def offline_answer(deps: AgentDeps) -> Outcome:
    """Answer the pending message as the active agent would."""
    text = plain(deps.message)
    if _HELLO.fullmatch(text):
        return _HI[deps.agent][deps.state.language]
    if _THANKS.fullmatch(text):
        return _WELCOME[deps.state.language]
    return await _ANSWERS[deps.agent](deps)


__all__ = ["offline_answer"]
