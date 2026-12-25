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


_THANKS = re.compile(
    r"(?:muito |ok,? |tudo bem,? |perfeito,? |thank |many |muchas )*"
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
    if _THANKS.fullmatch(plain(deps.message)):
        return _WELCOME[deps.state.language]
    return await _ANSWERS[deps.agent](deps)


__all__ = ["offline_answer"]
