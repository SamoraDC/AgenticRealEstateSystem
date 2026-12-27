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

from .property import answer_property
from .scheduling import answer_scheduling
from .search import answer_search

_ANSWERS: dict[AgentName, Callable[[AgentDeps], Awaitable[Outcome]]] = {
    "search_agent": answer_search,
    "property_agent": answer_property,
    "scheduling_agent": answer_scheduling,
}

_HELLO = re.compile(
    r"(?:(?:hi|hello|hey|there|good (?:morning|afternoon|evening)|how are you(?: doing)?|"
    r"alex|emma|mike)[\s,!?.]*)+"
)
_HI: dict[AgentName, str] = {
    "search_agent": "Hello! Tell me the area, your budget and how many bedrooms you need.",
    "property_agent": "Hello! What would you like to know about this home?",
    "scheduling_agent": "Hello! Which day and time work for your visit?",
}
_THANKS = re.compile(
    r"(?:(?:ok|okay|all right|perfect|great|no|many)[,.!]? )*"
    r"(?:thanks?|thank you|ok|okay|perfect|great|bye|goodbye)"
    r"(?: (?:so much|a lot|very much))?[\s!.]*"
)


async def offline_answer(deps: AgentDeps) -> Outcome:
    """Answer the pending message as the active agent would."""
    text = plain(deps.message)
    if _HELLO.fullmatch(text):
        return _HI[deps.agent]
    if _THANKS.fullmatch(text):
        return "You're welcome! I'm here if you need anything else."
    return await _ANSWERS[deps.agent](deps)


__all__ = ["offline_answer"]
