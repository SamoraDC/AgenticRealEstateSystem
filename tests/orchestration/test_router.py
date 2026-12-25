"""Routing without a model: clicks, clear requests, and staying put when in doubt."""

import pytest

from app.nlu import read_intent
from app.orchestration.router import Action, choose_route
from app.orchestration.state import ConversationState


def conversation(**values) -> ConversationState:
    return ConversationState(session_id="s", result_ids=["a", "b", "c"], **values)


@pytest.mark.parametrize(
    ("kind", "agent"),
    [
        ("search", "search_agent"),
        ("listing", "property_agent"),
        ("visit", "scheduling_agent"),
    ],
)
def test_a_click_decides_alone(kind, agent: str) -> None:
    route = choose_route(conversation(), "qualquer texto", Action(type=kind, property_id="b"))
    assert (route.agent, route.source, route.property_id) == (agent, "action", "b")


def test_a_result_number_opens_the_listing() -> None:
    route = choose_route(conversation(), "fale mais sobre a opção 2")
    assert (route.agent, route.source, route.property_id) == ("property_agent", "rule", "b")


def test_a_visit_to_a_numbered_result_goes_straight_to_scheduling() -> None:
    route = choose_route(conversation(), "quero agendar uma visita na opção 3")
    assert (route.agent, route.property_id) == ("scheduling_agent", "c")


def test_changing_the_listing_does_not_interrupt_the_scheduling() -> None:
    route = choose_route(conversation(active_agent="scheduling_agent"), "the second one")
    assert (route.agent, route.property_id) == ("scheduling_agent", "b")


def test_a_visit_without_any_listing_stays_with_the_search() -> None:
    empty = ConversationState(session_id="s")
    route = choose_route(empty, "quero agendar uma visita")
    assert (route.agent, route.source) == ("search_agent", "sticky")


def test_a_new_search_leaves_the_listing() -> None:
    state = conversation(active_agent="property_agent", selected_id="a")
    assert choose_route(state, "tem algo mais barato?").agent == "search_agent"


def test_filters_alone_are_a_search_even_while_a_visit_is_arranged() -> None:
    state = conversation(active_agent="scheduling_agent", selected_id="a")
    route = choose_route(state, "studios em New York, NY")
    assert (route.agent, route.source) == ("search_agent", "rule")


def test_filters_may_answer_which_home_to_visit() -> None:
    state = conversation(active_agent="scheduling_agent")
    assert choose_route(state, "casa em Doral").agent == "scheduling_agent"
    assert choose_route(state, "procuro uma casa em Doral").agent == "search_agent"


@pytest.mark.parametrize(
    "message",
    ["quanto é o aluguel?", "não gostei da opção 2", "opção 9", "sim", "segunda às 10h"],
)
def test_stays_with_the_same_agent_when_in_doubt(message: str) -> None:
    for agent in ("search_agent", "property_agent", "scheduling_agent"):
        route = choose_route(conversation(active_agent=agent, selected_id="a"), message)
        assert (route.agent, route.source, route.property_id) == (agent, "sticky", None)


def test_the_router_only_reads_the_state() -> None:
    state = conversation(active_agent="property_agent", selected_id="a")
    before = state.model_copy(deep=True)
    choose_route(state, "quero visitar a opção 2")
    assert state == before
    assert read_intent("quero visitar a opção 2") == "visit"
