"""Decides who answers a message, using the cheapest evidence that is enough.

1. A click says exactly what the customer wants.
2. A rule recognizes requests that leave no doubt ("I want to visit option 2").
3. Otherwise the agent already in the conversation stays, and it can hand over if needed.

Asking a model to route every message would spend one more request each time, and the free plans
give around a hundred requests a day per model.
"""

from dataclasses import dataclass
from typing import Literal

from app.models.base import ApiModel
from app.nlu import only_filters, read_intent, result_reference

from .state import AgentName, ConversationState


class Action(ApiModel):
    """A click in the interface."""

    type: Literal["search", "listing", "visit"]
    property_id: str | None = None


@dataclass(frozen=True)
class Route:
    """Who answers, why, and which listing the message is about."""

    agent: AgentName
    source: Literal["action", "rule", "sticky"]
    detail: str
    property_id: str | None = None


_AGENT_FOR: dict[str, AgentName] = {
    "search": "search_agent",
    "listing": "property_agent",
    "visit": "scheduling_agent",
}


def choose_route(state: ConversationState, message: str, action: Action | None = None) -> Route:
    """Return the route of a message. It reads the state and changes nothing."""
    if action is not None:
        return Route(_AGENT_FOR[action.type], "action", action.type, action.property_id)

    intent = read_intent(message)
    number = result_reference(message) if intent else None
    named = state.result_id(number) if number else None

    if intent == "visit" and (named or state.selected_id or state.result_ids):
        return Route("scheduling_agent", "rule", "visit", named)
    # Mike may have just asked which home to visit, and "house in Doral" may be the answer.
    choosing = state.active_agent == "scheduling_agent" and state.selected_id is None
    if intent == "search" and not (choosing and only_filters(message)):
        return Route("search_agent", "rule", "search", named)
    if named:
        # While a visit is being arranged, "the second one" only changes which home to visit.
        visiting = state.active_agent == "scheduling_agent"
        agent: AgentName = "scheduling_agent" if visiting else "property_agent"
        return Route(agent, "rule", f"result {number}", named)
    return Route(state.active_agent, "sticky", "same agent")
