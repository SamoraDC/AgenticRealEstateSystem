"""What the code corrects in a model: a filter it misread, an hour nobody chose, an amount."""

import pytest

from tests.support import BRICKELL, Script, call, say, service

EMMA = {"agent": "property_agent", "property_id": "prop_010"}
MIKE = {"agent": "scheduling_agent", "property_id": "prop_010"}


async def test_the_filters_that_the_model_forgot_are_added() -> None:
    wishes = ["2 bedrooms", "quiet, with a pool"]
    search = call("search_properties", city="Brickell", state="FL", wishes=wishes)
    script = Script(search, "I found two options. The first one is the cheapest.")
    chat = service(script)
    reply = await say(chat, "Hi, I'm looking for a 2 bedroom apartment in Brickell up to $6,000")
    state = chat.load(reply.session_id)
    assert (state.criteria.min_bedrooms, state.criteria.max_bedrooms) == (2, 2)
    assert (state.criteria.max_price, state.criteria.property_type) == (6000, "Apartment")
    assert state.wishes == ["quiet, with a pool"], "2 bedrooms is a filter now"
    fixed = "Corrected by the message: type Apartment or Condo; rent up to $6,000; bedrooms 2."
    assert fixed in script.read()
    assert chat.traces.latest(1)[0]["guardrails"] == ["filters"]


@pytest.mark.parametrize(
    ("message", "sent", "expected"),
    [
        (
            "I want 3 bedrooms in Brickell up to $1,500",
            {"city": "Brickell", "min_price": 1500, "min_bedrooms": 3},
            {"max_price": 1500, "min_bedrooms": 3, "max_bedrooms": 3},
        ),
        (
            "apartments in Brickell",
            {"city": "Miami", "state": "FL", "property_type": "Condo"},
            {},
        ),
        (
            "Brickell with a pool",
            {"city": "Brickell", "wishes": ["pool"]},
            {"amenities": ["pool"]},
        ),
    ],
)
async def test_a_wrong_reading_of_a_clear_message_is_corrected(message, sent, expected) -> None:
    chat = service(Script(call("search_properties", **sent), "Here is what I found."))
    reply = await say(chat, message)
    found = chat.load(reply.session_id).criteria.active()
    assert found.pop("city") == "Brickell"
    assert found.pop("property_type", "Apartment") == "Apartment"
    assert found == expected


async def test_a_filter_written_as_a_wish_is_a_filter() -> None:
    message = "actually, is there something quieter with 2 bedrooms in Wynwood?"
    wishes = ["Wynwood", "2 bedrooms", "pool", "quiet"]
    script = Script(call("search_properties", city="Miami", wishes=wishes), "I found options.")
    chat = service(script)
    reply = await say(chat, message)
    state = chat.load(reply.session_id)
    assert (state.criteria.city, state.criteria.max_bedrooms) == ("Wynwood", 2)
    assert state.criteria.amenities == [], "a pool may be just a preference"
    assert state.wishes == ["pool", "quiet"]


@pytest.mark.parametrize(
    ("message", "sent", "used"),
    [
        ("do you have a cheaper one in Wynwood?", "Miami", "Wynwood"),
        ("a home with a lot of light in Wynwood, Miami", "Miami", "Wynwood"),
        ("I live in Wynwood and any place in Miami is fine", "Miami", "Miami"),
        ("I didn't like Wynwood, what else is there?", "Miami", "Miami"),
        ("something near my job, in Wynwood", "Brickell", "Brickell"),
    ],
)
async def test_the_place_is_the_one_that_the_customer_named(message, sent, used) -> None:
    chat = service(Script(call("search_properties", city=sent), "I found some options."))
    reply = await say(chat, message)
    assert chat.load(reply.session_id).criteria.city == used


async def test_results_cannot_be_announced_without_a_search() -> None:
    script = Script(
        "I found 15 condos in Miami Beach. The cheapest one costs $900.",
        call("search_properties", city="Miami Beach", property_type="Condo"),
        "I found several condos. The first one is the cheapest.",
    )
    chat = service(script)
    reply = await say(chat, "Show me condos in Miami Beach")
    assert "The customer asked for listings. Call search_properties." in script.read()
    assert reply.answered_by == "model"
    assert reply.results
    assert chat.traces.latest(1)[0]["guardrails"] == ["search"]


@pytest.mark.parametrize("again", ["condos in Miami Beach", "show me other listings"])
async def test_a_model_that_never_searches_is_replaced_by_the_rules(again) -> None:
    search = call("search_properties", city="Brickell")
    script = Script(search, "Here are some options.", "I found 15 condos.", "I told you, 15.")
    chat = service(script)
    reply = await say(chat, "homes in Brickell with a pool", again)
    assert reply.answered_by == "rules"
    assert reply.message.content.startswith(("I found", "Here are options", "You have already"))
    assert chat.traces.latest(1)[0]["guardrails"] == ["search", "search"]


async def test_with_nothing_to_search_for_a_question_is_fine() -> None:
    reply = await say(service(Script("Where do you work?")), "I need a place near my work")
    assert reply.message.content == "Where do you work?"


async def test_a_new_filter_is_saved_even_if_the_homes_on_screen_fit() -> None:
    script = Script(
        call("search_properties", city="Wynwood", property_type="Studio"),
        "Two studios match.",
        "Both studios fit your budget.",
        call("search_properties", max_price=2000),
        "Both studios fit your budget.",
    )
    chat = service(script)
    reply = await say(chat, "studios in Wynwood", "my budget is $2,000")
    assert (
        "The customer has just given filters that are not in use: rent up to $2,000"
        in script.read()
    )
    assert chat.load(reply.session_id).criteria.max_price == 2000
    assert reply.answered_by == "model"
    assert chat.traces.latest(1)[0]["guardrails"] == ["filters"]


async def test_a_question_about_the_results_is_not_a_filter() -> None:
    script = Script(BRICKELL, "I found 3 options in Brickell.", "All three of them have a pool.")
    reply = await say(service(script), "2 bedrooms in Brickell up to 6k", "do they have a pool?")
    assert reply.message.content == "All three of them have a pool."
    assert reply.results == []


async def test_an_empty_search_says_how_far_the_budget_is() -> None:
    search = call("search_properties", city="Brickell", min_bedrooms=3, max_price=1500)
    script = Script(search, "There is nothing up to $1,500. The closest one costs $4,700.")
    message = "I want 3 bedrooms in Brickell up to $1,500"
    await say(service(script), message)
    assert "Listings found by dropping one filter: price: 7." in script.read()
    assert "The rent closest to the limit is $4,700." in script.read()

    reply = await say(service(), message)
    assert "Without the price limit I find 7." in reply.message.content
    assert "The rent closest to the limit is $4,700." in reply.message.content


async def test_a_filter_already_in_use_is_not_added_again() -> None:
    script = Script(
        BRICKELL,
        "I found options in Brickell.",
        call("search_properties", amenities=["gym"]),
        "With a gym these are left.",
        call("search_properties"),
        "With a pool too, these are left.",
    )
    chat = service(script)
    reply = await say(chat, "2 bedrooms in Brickell up to 6k", "in Brickell with a gym")
    assert "Corrected by the message" not in script.read()
    reply = await chat.chat(reply.session_id, "with a pool")
    assert chat.load(reply.session_id).criteria.amenities == ["gym", "pool"]
    assert "Corrected by the message: must have gym, pool" in script.read()


@pytest.mark.parametrize(
    ("message", "sent"),
    [
        ("Brickell up to 5k, but I can go up to 6k", {"city": "Brickell", "max_price": 6000}),
        ("forget the 5k limit in Brickell", {"city": "Brickell", "remove": ["price"]}),
        ("a pool would be nice, in Brickell", {"city": "Brickell", "wishes": ["maybe a pool"]}),
        ("I live in a 3 bedroom in Doral today, I want Brickell", {"city": "Brickell"}),
        ("I make 8k and work in Doral, I want Brickell", {"city": "Brickell"}),
    ],
)
async def test_the_model_decides_what_the_customer_meant(message: str, sent: dict) -> None:
    chat = service(Script(call("search_properties", **sent), "Here are some options."))
    reply = await say(chat, message)
    found = chat.load(reply.session_id).criteria
    assert found.city == "Brickell"
    assert found.max_price == sent.get("max_price")
    assert (found.amenities, found.min_bedrooms) == ([], None)


async def test_an_impossible_hour_goes_back_to_the_model() -> None:
    script = Script(
        call("prepare_visit", day="2026-12-27", hour="10:00"),
        "There are no visits on Sundays. Does Monday at 10:00 work for you?",
    )
    reply = await say(service(script), "Sunday at 10am", **MIKE)
    assert "There are no visits on Sundays" in script.read()
    assert reply.visit_draft is None


async def test_a_refused_day_is_not_suggested_to_the_model() -> None:
    script = Script(call("prepare_visit", day="2026-12-30", hour="14:00"))
    await say(service(script), "Tuesday doesn't work, can it be Wednesday at 2pm?", **MIKE)
    assert "read from the message: 2026-12-30 (Wednesday) 2:00 PM" in script.prompt()


async def test_a_day_and_an_hour_are_not_asked_twice() -> None:
    script = Script(
        "Which day and time work best for you?",
        call("prepare_visit", day="2026-12-29", hour="14:00"),
    )
    chat = service(script)
    reply = await say(chat, "Tuesday at 2pm", **MIKE)
    assert "2026-12-29 at 2:00 PM, which is free" in script.read()
    assert str(reply.visit_draft.day) == "2026-12-29"
    assert chat.traces.latest(1)[0]["guardrails"] == ["visit"]


@pytest.mark.parametrize(
    "offer",
    [
        "I have Monday, 12/28, at 10:00 AM or Tuesday, 12/29, at 2:00 PM. Which one do you prefer?",
        "I have 2026-12-28 at 10:00 or 2026-12-29 at 14:00. Which one do you prefer?",
    ],
)
async def test_only_the_customer_chooses_the_hour(offer: str) -> None:
    chosen = call("prepare_visit", day="2026-12-28", hour="10:00")
    script = Script(chosen, offer, chosen)
    chat = service(script)
    reply = await say(chat, "I want to schedule a visit", **EMMA)
    assert (reply.agent_name, reply.visit_draft) == ("Mike", None)
    assert "The customer did not say the day and the hour" in script.read()
    assert "If they left it to you, call it again" in script.read()
    assert chat.traces.latest(1)[0]["guardrails"] == ["visit"]

    reply = await chat.chat(reply.session_id, "the first one")
    assert f"{reply.visit_draft.day} {reply.visit_draft.at:%H:%M}" == "2026-12-28 10:00"
    assert len(script.requests) == 3


async def test_an_hour_alone_belongs_to_the_day_that_was_offered() -> None:
    script = Script(
        "On Tuesday, December 29, I have 9:00 AM, 10:00 AM and 11:00 AM. Which one works?",
        call("prepare_visit", day="2026-12-28", hour="10:00 AM"),
        call("prepare_visit", day="2026-12-29", hour="10:00 AM"),
    )
    reply = await say(service(script), "can I go on Tuesday morning?", "10am works", **MIKE)
    assert "Date or time read from the message: 2026-12-29 (Tuesday) 10:00 AM" in script.prompt()
    assert "The message seems to ask for Tuesday, 2026-12-29" in script.read()
    assert str(reply.visit_draft.day) == "2026-12-29"


async def test_noon_is_not_accepted_when_it_was_not_offered() -> None:
    script = Script(
        "I have Monday, 12/28, at 10:00 AM or at 2:00 PM. Which one do you prefer?",
        call("prepare_visit", day="2026-12-28", hour="12:00 PM"),
        "Do you prefer 10:00 AM or 2:00 PM?",
    )
    reply = await say(service(script), "which times do you have?", "either one is fine", **MIKE)
    assert "The customer did not say the hour" in script.read()
    assert reply.visit_draft is None


async def test_there_are_no_hours_to_offer_without_a_listing() -> None:
    script = Script(
        BRICKELL,
        "I found 3 options in Brickell.",
        call("check_day", day="2026-12-26"),
        "I can offer tomorrow, 12/26, at 10:00 AM or at 2:00 PM. Which time do you prefer?",
        "Which of the three options do you want to visit?",
    )
    chat = service(script)
    reply = await say(chat, "2 bedrooms in Brickell up to 6k", "I want to schedule a visit")
    assert "Chosen listing: none yet, so there are no hours to offer" in script.prompt(2)
    assert "Ask which result they want to visit" in script.read()
    assert reply.message.content == "Which of the three options do you want to visit?"
    assert chat.traces.latest(1)[0]["guardrails"] == ["visit"]


async def test_an_offer_is_still_valid_after_a_question() -> None:
    script = Script(
        "I have Monday, 12/28, at 10:00 AM or Tuesday, 12/29, at 2:00 PM. Which one do you prefer?",
        call("transfer_to_property_agent", reason="asks about pets"),
        "Cats are allowed.",
        call("transfer_to_scheduling_agent", reason="chose the first hour"),
        call("prepare_visit", day="2026-12-28", hour="10:00"),
    )
    messages = ("which times do you have?", "are cats allowed?", "then I want the first one")
    reply = await say(service(script), *messages, **MIKE)
    assert str(reply.visit_draft.day) == "2026-12-28"
    assert len(script.requests) == 5


async def test_the_day_and_the_hour_may_come_in_two_messages() -> None:
    script = Script(
        "What time works for you?", call("prepare_visit", day="2026-12-29", hour="14:00")
    )
    reply = await say(service(script), "it can be Tuesday", "at two in the afternoon", **MIKE)
    assert (str(reply.visit_draft.day), len(script.requests)) == ("2026-12-29", 2)


async def test_a_miscounted_weekday_is_corrected() -> None:
    script = Script(
        call("prepare_visit", day="2026-12-30", hour="14:00"),
        call("prepare_visit", day="2026-12-29", hour="14:00"),
    )
    reply = await say(service(script), "Tuesday at 2pm", **MIKE)
    assert "The message seems to ask for Tuesday, 2026-12-29" in script.read()
    assert str(reply.visit_draft.day) == "2026-12-29"


async def test_a_model_that_is_sure_of_the_hour_is_heard() -> None:
    late = call("prepare_visit", day="2026-12-29", hour="17:00")
    reply = await say(service(Script(late, late)), "Tuesday, as late as possible", **MIKE)
    assert f"{reply.visit_draft.at:%H:%M}" == "17:00"


async def test_a_model_that_keeps_asking_does_not_hold_the_visit() -> None:
    chat = service(Script("Which day do you prefer?", "And at what time?"))
    reply = await say(chat, "Tuesday at 2pm", **MIKE)
    assert reply.answered_by == "rules"
    assert (str(reply.visit_draft.day), f"{reply.visit_draft.at:%H:%M}") == ("2026-12-29", "14:00")


async def test_an_invented_amount_is_corrected_before_it_is_sent() -> None:
    script = Script("The fees are $450 a month.", "The listing does not mention the fees.")
    chat = service(script)
    reply = await say(chat, "how much are the fees?", **EMMA)
    assert reply.message.content == "The listing does not mention the fees."
    assert chat.traces.latest(1)[0]["guardrails"] == ["amount"]


async def test_a_model_that_insists_is_replaced_by_the_rules() -> None:
    script = Script("The fees are $450 a month.", "Yes, they are $450 a month.")
    reply = await say(service(script), "how much are the fees?", **EMMA)
    assert reply.answered_by == "rules"
    assert "450" not in reply.message.content
    assert "The listing does not mention the fees" in reply.message.content


async def test_an_answer_in_another_language_never_reaches_the_customer() -> None:
    foreign = "Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    script = Script(foreign, "It is available now.")
    reply = await say(service(script), "is it available?", **EMMA)
    assert "Write the same answer in English." in script.read()
    assert (reply.answered_by, reply.message.content) == ("model", "It is available now.")

    reply = await say(service(Script(foreign, foreign)), "is it available?", **EMMA)
    assert (reply.answered_by, reply.message.content) == ("rules", "It is available now.")
