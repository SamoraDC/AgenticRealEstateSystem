"""The conversation as the interface sees it, answered by the rules."""

import pytest

from app.agents.guardrails import review
from app.data import DataSourceUnavailable
from app.nlu import LANGUAGES
from app.orchestration.router import Action
from app.orchestration.service import ListingNotFound, SessionNotFound
from app.orchestration.state import AGENT_NAMES
from tests.support import service


@pytest.mark.parametrize("language", LANGUAGES)
async def test_every_suggestion_leads_somewhere(language) -> None:
    chat = service()
    start = await chat.start(mode="mock", language=language)
    for suggestion in start.suggestions:
        reply = await chat.start(mode="mock", language=language)
        reply = await chat.chat(reply.session_id, suggestion)
        assert reply.results, suggestion
        assert reply.language == language


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("agent", AGENT_NAMES)
async def test_the_welcome_speaks_the_language_and_breaks_no_rule(language, agent) -> None:
    chat = service()
    reply = await chat.start(mode="mock", language=language, agent=agent, property_id="prop_010")
    seen = f"{reply.selected.model_dump_json()} {reply.message.content}"
    assert review(reply.message.content, seen=seen, language=language) is None


@pytest.mark.parametrize("language", LANGUAGES)
async def test_the_suggested_times_can_be_booked(language) -> None:
    chat = service()
    options = {"language": language, "agent": "scheduling_agent", "property_id": "prop_010"}
    start = await chat.start(mode="mock", **options)
    assert len(start.suggestions) == 3
    for suggestion in start.suggestions:
        reply = await chat.start(mode="mock", **options)
        reply = await chat.chat(reply.session_id, suggestion)
        assert reply.visit_draft, suggestion
        chat.visits.check(reply.selected, reply.visit_draft.day, reply.visit_draft.at)


@pytest.mark.parametrize("language", LANGUAGES)
async def test_a_question_just_answered_is_not_suggested_again(language) -> None:
    chat = service()
    reply = await chat.start(
        mode="mock", language=language, agent="property_agent", property_id="prop_010"
    )
    first, second, visit = reply.suggestions
    reply = await chat.chat(reply.session_id, first)
    assert reply.suggestions == [second, visit]
    reply = await chat.chat(reply.session_id, second)
    assert reply.suggestions == [first, visit]


async def test_clicks_carry_the_listing() -> None:
    chat = service()
    reply = await chat.start(mode="mock", language="pt")
    reply = await chat.chat(reply.session_id, "studios em Wynwood")
    card = reply.results[1]
    action = Action(type="visit", property_id=card.listing.id)
    reply = await chat.chat(reply.session_id, "Quero visitar este", action)
    assert reply.agent_name == "Mike"
    assert reply.selected.id == card.listing.id


async def test_more_results_continue_the_numbering() -> None:
    chat = service()
    reply = await chat.start(mode="mock", language="pt")
    reply = await chat.chat(reply.session_id, "apartamentos em Miami Beach")
    assert [card.number for card in reply.results] == [1, 2, 3, 4, 5]
    first = {card.listing.id for card in reply.results}
    reply = await chat.chat(reply.session_id, "mostrar mais opções")
    assert [card.number for card in reply.results] == [6, 7, 8, 9, 10]
    assert not first & {card.listing.id for card in reply.results}
    wanted = reply.results[1].listing.id
    reply = await chat.chat(reply.session_id, "fale sobre a opção 7")
    assert reply.selected.id == wanted


async def test_a_restart_does_not_erase_the_conversation() -> None:
    chat = service()
    reply = await chat.start(mode="mock", language="pt")
    await chat.chat(reply.session_id, "studios em Wynwood até 2000")
    state = chat.load(reply.session_id)
    assert state.criteria.city == "Wynwood"
    assert [line.role for line in state.dialogue] == ["assistant", "user", "assistant"]


async def test_unknown_sessions_listings_and_modes_are_errors() -> None:
    chat = service()
    with pytest.raises(SessionNotFound):
        await chat.chat("guess", "oi")
    with pytest.raises(SessionNotFound):
        chat.end("guess")
    with pytest.raises(ListingNotFound):
        await chat.start(mode="mock", property_id="nope")
    with pytest.raises(DataSourceUnavailable, match="RENTCAST_API_KEY"):
        await chat.start(mode="real")
    reply = await chat.start(mode="mock")
    with pytest.raises(ListingNotFound):
        await chat.chat(reply.session_id, "hi", Action(type="listing", property_id="nope"))
    chat.end(reply.session_id)
    with pytest.raises(SessionNotFound):
        chat.load(reply.session_id)


async def test_the_trace_explains_the_turn_without_the_words() -> None:
    chat = service()
    reply = await chat.start(mode="mock", language="pt")
    await chat.chat(reply.session_id, "studios em Wynwood, segredo-123")
    trace = chat.traces.latest(1)[0]
    assert trace["answered_by"] == "offline"
    assert trace["runs"][0]["agent"] == "search_agent"
    assert trace["tool_calls"][0]["name"] == "search_properties"
    assert "segredo-123" not in str(trace)
    assert reply.session_id not in str(trace)
