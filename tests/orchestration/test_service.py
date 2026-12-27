"""The conversation as the interface sees it, answered by the rules."""

import pytest

from app.agents.guardrails import review
from app.data import DataSourceUnavailable
from app.orchestration.router import Action
from app.orchestration.service import ListingNotFound, SessionNotFound
from app.orchestration.state import AGENT_NAMES
from tests.support import say, service


async def test_every_suggestion_leads_somewhere() -> None:
    chat = service()
    for suggestion in (await say(chat)).suggestions:
        reply = await say(chat, suggestion)
        assert reply.results, suggestion
        for next_step in reply.suggestions:
            after = await say(chat, suggestion, next_step)
            assert after.results or after.selected or "I found no " in after.message.content


@pytest.mark.parametrize("agent", AGENT_NAMES)
async def test_the_welcome_breaks_no_rule(agent) -> None:
    reply = await say(service(), agent=agent, property_id="prop_010")
    seen = f"{reply.selected.model_dump_json()} {reply.message.content}"
    assert review(reply.message.content, seen=seen) is None


async def test_the_suggested_times_can_be_booked() -> None:
    chat = service()
    options = {"agent": "scheduling_agent", "property_id": "prop_010"}
    start = await say(chat, **options)
    assert len(start.suggestions) == 3
    for suggestion in start.suggestions:
        reply = await say(chat, suggestion, **options)
        assert reply.visit_draft, suggestion
        chat.visits.check(reply.selected, reply.visit_draft.day, reply.visit_draft.at)


async def test_the_times_of_the_answer_become_the_suggestions() -> None:
    mike = {"agent": "scheduling_agent", "property_id": "prop_010"}
    reply = await say(service(), "can I go on Tuesday morning?", **mike)
    assert "9:00 AM, 10:00 AM and 11:00 AM" in reply.message.content
    assert reply.suggestions == [f"Tuesday, December 29 at {hour}:00 AM" for hour in (9, 10, 11)]
    reply = await say(service(), "at 2pm", **mike)
    days = ("Monday, December 28", "Tuesday, December 29", "Wednesday, December 30")
    assert reply.suggestions == [f"{day} at 2:00 PM" for day in days]


async def test_a_question_just_answered_is_not_suggested_again() -> None:
    chat = service()
    reply = await say(chat, agent="property_agent", property_id="prop_010")
    first, second, visit = reply.suggestions
    reply = await chat.chat(reply.session_id, first)
    assert reply.suggestions == [second, visit]
    reply = await chat.chat(reply.session_id, second)
    assert reply.suggestions == [first, visit]
    reply = await chat.chat(reply.session_id, "does it have a pool? and is the rent fair?")
    assert reply.suggestions == [second, visit]


async def test_clicks_carry_the_listing() -> None:
    chat = service()
    reply = await say(chat, "studios in Wynwood")
    card = reply.results[1]
    action = Action(type="visit", property_id=card.listing.id)
    reply = await chat.chat(reply.session_id, "I want to visit this one", action)
    assert reply.agent_name == "Mike"
    assert reply.selected.id == card.listing.id


@pytest.mark.parametrize("more", ["Show more options", "show me other listings"])
async def test_more_results_continue_the_numbering(more) -> None:
    chat = service()
    reply = await say(chat, "apartments in Miami Beach")
    assert [card.number for card in reply.results] == [1, 2, 3, 4, 5]
    first = {card.listing.id for card in reply.results}
    reply = await chat.chat(reply.session_id, more)
    assert [card.number for card in reply.results] == [6, 7, 8, 9, 10]
    assert not first & {card.listing.id for card in reply.results}
    wanted = reply.results[1].listing.id
    reply = await chat.chat(reply.session_id, "tell me about option 7")
    assert reply.selected.id == wanted


async def test_a_restart_does_not_erase_the_conversation() -> None:
    chat = service()
    reply = await say(chat, "studios in Wynwood up to 2000")
    state = chat.load(reply.session_id)
    assert state.criteria.city == "Wynwood"
    assert [line.role for line in state.dialogue] == ["assistant", "user", "assistant"]


async def test_unknown_sessions_listings_and_modes_are_errors() -> None:
    chat = service()
    with pytest.raises(SessionNotFound):
        await chat.chat("guess", "hi")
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
    reply = await say(chat, "studios in Wynwood, secret-123")
    trace = chat.traces.latest(1)[0]
    assert trace["answered_by"] == "offline"
    assert trace["runs"][0]["agent"] == "search_agent"
    assert trace["tool_calls"][0]["name"] == "search_properties"
    assert "secret-123" not in str(trace)
    assert reply.session_id not in str(trace)
