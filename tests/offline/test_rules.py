"""What the customer reads when no model answers. Today is Friday, December 25, 2026."""

import pytest

from app.data import DataSourceUnavailable, LocalCatalog, UnsupportedSearch
from app.models import SearchCriteria
from app.offline.search import describe_filters
from tests.support import QuietCatalog, say, service


async def ask(message: str, listing: str = "prop_010", agent="property_agent"):
    """Open a chat about a listing, ask one thing and return the reply."""
    return await say(service(), message, agent=agent, property_id=listing)


@pytest.mark.parametrize(
    ("message", "expected", "unexpected"),
    [
        # A word that also means something else
        ("do I need renters insurance?", "whether insurance is required", "$"),
        ("is it a safe neighborhood?", "I cannot assess safety", "The listing"),
        ("is a security deposit required?", "the deposit", "I cannot assess"),
        ("how much is the rent with fees?", "$8,150", "deposit"),
        ("does it get natural light?", "natural light", "includes"),
        ("can I move in January?", "available now", "does not mention"),
        ("can I paint the walls?", "changes to the home", "available now"),
        ("how much is parking?", "the price of parking", "$"),
        ("which neighborhood is it in?", "9591 Washington Ave", "I cannot assess"),
        # What the listing does not say has a name
        ("is there an elevator?", "does not mention whether there is an elevator", "rent"),
        ("is it furnished?", "does not mention whether it is furnished", "deposit"),
        ("how much is the deposit?", "does not mention the deposit", "rent"),
        ("how many parking spaces?", "how many parking spaces there are", "deposit"),
        (
            "which floor is it on and can I smoke?",
            "which floor it is on and the smoking rules",
            "rent",
        ),
        # What it does say is answered
        ("does it have air conditioning?", "Yes, the listing mentions air conditioning", "not"),
        ("is there a pool?", "Yes, the listing mentions a pool.", "not"),
        ("a valet or a wine cellar?", "does not mention a valet or a wine cellar", "Yes"),
        ("how much is it?", "The rent is $8,150 a month", "does not mention"),
        ("how big is it?", "sq ft", "does not mention"),
        ("who is the landlord?", "has no contact", "did not understand"),
        # When nothing was understood, it says so
        ("xyz?", "did not understand", "$"),
        ("does it come with a robot?", "did not understand", "$"),
        ("good morning", "Hello!", "$"),
        ("tell me more about the condo at 9591 Washington Ave", "About the condo at 9591", "not"),
    ],
)
async def test_emma_answers_what_was_asked(message, expected, unexpected) -> None:
    reply = await ask(message)
    assert reply.agent_name == "Emma"
    assert expected in reply.message.content
    assert unexpected not in reply.message.content


async def test_emma_quotes_the_advertiser_before_saying_that_it_is_missing() -> None:
    reply = await ask("is it near the metro?", listing="prop_001")
    assert 'The listing says: "Close to public transportation."' in reply.message.content


@pytest.mark.parametrize("message", ["is there another one like this?", "anything similar?"])
async def test_similar_listings_are_a_search(message) -> None:
    reply = await ask(message)
    assert reply.agent_name == "Alex"
    assert reply.results
    # South Beach is part of Miami Beach
    assert {card.listing.city for card in reply.results} <= {"Miami Beach", "South Beach"}
    assert all(card.listing.bedrooms == 1 for card in reply.results)


async def test_mike_passes_questions_about_the_home_to_emma() -> None:
    reply = await ask("is there an elevator?", agent="scheduling_agent")
    assert reply.agent_name == "Emma"
    assert "elevator" in reply.message.content


@pytest.mark.parametrize("message", ["?", "what times are available?", "which days are free?"])
async def test_mike_says_which_days_are_free(message) -> None:
    days = "Monday (12/28), Tuesday (12/29) and Wednesday (12/30)"
    chat = service()
    start = await chat.start(mode="mock", agent="scheduling_agent", property_id="prop_010")
    assert days in start.message.content
    reply = await chat.chat(start.session_id, message)
    assert reply.agent_name == "Mike"
    assert days in reply.message.content


@pytest.mark.parametrize(
    ("message", "expected", "unexpected"),
    [
        ("I can't on Tuesday at 10am", "Which day and time", "The form"),
        (
            "Tuesday doesn't work, can it be Wednesday at 2pm?",
            "Wednesday, December 30 at 2:00 PM",
            "Tuesday",
        ),
        ("Tuesday after 3pm", "3:00 PM, 4:00 PM and 5:00 PM", "2:00 PM"),
        ("Tuesday between 10am and noon", "10:00 AM and 11:00 AM", "12:00 PM"),
    ],
)
async def test_mike_offers_only_what_suits(message, expected, unexpected) -> None:
    content = (await ask(message, agent="scheduling_agent")).message.content
    assert expected in content
    assert unexpected not in content


@pytest.mark.parametrize("greeting", ["Hi!", "Hello", "Good morning, Emma"])
async def test_a_greeting_is_answered_with_a_greeting(greeting) -> None:
    assert (await ask(greeting)).message.content.startswith("Hello!")


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"min_bedrooms": 2, "max_bedrooms": 2}, "with 2 bedrooms"),
        ({"min_bedrooms": 1, "max_bedrooms": 1}, "with 1 bedroom"),
        ({"min_bedrooms": 2, "max_bedrooms": 3}, "with 2 to 3 bedrooms"),
        ({"max_bedrooms": 2}, "with up to 2 bedrooms"),
        ({"min_bedrooms": 3}, "with 3 or more bedrooms"),
        ({"min_bathrooms": 2}, "with 2 or more bathrooms"),
        ({"min_square_footage": 1076}, "from 1,076 sq ft"),
        ({"max_square_footage": 1200}, "up to 1,200 sq ft"),
        ({"amenities": ["pool", "ocean_view"]}, "with a pool and an ocean view"),
        ({"amenities": ["parking"]}, "with parking"),
    ],
)
def test_the_filters_in_use_are_described(filters, expected) -> None:
    assert describe_filters(SearchCriteria(**filters)) == f" {expected}"


@pytest.mark.parametrize(
    ("message", "unchecked"),
    [
        ("2 bedrooms in Brickell with a pool that allows dogs", "a pool or dogs"),
        ("2 bedrooms in Brickell with a pool and a gym", "a pool or a gym"),
        ("2 bedrooms in Brickell that accept cats", "cats"),
    ],
)
async def test_a_filter_nobody_could_check_is_never_claimed(message, unchecked) -> None:
    reply = await say(service(source=QuietCatalog()), message)
    found, caveat = reply.message.content.rsplit("? ", 1)
    assert "Brickell" in found
    assert not any(word in found for word in unchecked.split(" or "))
    assert unchecked in caveat


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (DataSourceUnavailable("RentCast refused the API key."), "are not available right now"),
        (UnsupportedSearch("Which state is Austin in?"), "one city at a time, with its state"),
    ],
)
async def test_a_failure_is_explained_without_technical_details(failure, expected) -> None:
    class Broken(LocalCatalog):
        async def search(self, criteria):
            raise failure

    content = (await say(service(source=Broken()), "2 bedrooms in Brickell")).message.content
    assert expected in content
    assert str(failure) not in content


async def test_limits_that_exclude_each_other_are_asked_again() -> None:
    reply = await say(service(), "2 bedrooms in Brickell, minimum 3000 and maximum 2000")
    expected = "The minimum is higher than the maximum. What are the two values?"
    assert reply.message.content == expected


@pytest.mark.parametrize("message", ["2 bedrooms in Brickell", "penthouses in Miami Beach"])
async def test_a_home_without_a_rent_is_not_free(message) -> None:
    class NoRents(LocalCatalog):
        async def search(self, criteria):
            homes = await super().search(criteria)
            return [home.model_copy(update={"price": None}) for home in homes]

    reply = await say(service(source=NoRents()), message)
    assert reply.results
    assert "$" not in reply.message.content


async def test_amenities_add_up_until_the_customer_gives_one_up() -> None:
    chat = service()
    first = await say(chat, "2 bedrooms in Brickell with a gym", "and a rooftop")
    assert "with a gym and a rooftop" in first.message.content
    second = await chat.chat(first.session_id, "remove the gym")
    assert "with a rooftop" in second.message.content
    assert "gym" not in second.message.content
    third = await chat.chat(first.session_id, "I don't need a rooftop anymore")
    assert third.total_found > first.total_found
    assert not chat.load(first.session_id).criteria.amenities


@pytest.mark.parametrize(
    ("messages", "day", "at"),
    [
        (("can I go on Tuesday morning?", "10am works"), "2026-12-29", "10:00:00"),
        (("can I go on Tuesday morning?", "what about 3pm?"), "2026-12-29", "15:00:00"),
        (("at 2pm", "Wednesday"), "2026-12-30", "14:00:00"),
    ],
)
async def test_an_answer_to_an_offer_completes_it(messages, day, at) -> None:
    mike = {"agent": "scheduling_agent", "property_id": "prop_010"}
    draft = (await say(service(), *messages, **mike)).visit_draft
    assert (str(draft.day), str(draft.at)) == (day, at)


async def test_another_part_of_the_day_is_not_the_hour_offered() -> None:
    mike = {"agent": "scheduling_agent", "property_id": "prop_010"}
    reply = await say(service(), "at 2pm", "Wednesday morning", **mike)
    assert reply.visit_draft is None
    assert "9:00 AM, 10:00 AM and 11:00 AM" in reply.message.content


async def test_yes_after_one_result_opens_it() -> None:
    found = await say(service(), "penthouses in Miami Beach")
    assert found.total_found == 1
    reply = await say(service(), "penthouses in Miami Beach", "yes, please")
    assert reply.agent_name == "Emma"
    assert reply.selected.id == found.results[0].listing.id


async def test_yes_after_several_results_asks_which() -> None:
    reply = await say(service(), "2 bedrooms in Brickell", "yes")
    assert "Tell me its number, from 1 to 5" in reply.message.content


async def test_the_cheapest_is_an_order_and_cheaper_is_a_limit() -> None:
    search = ("2 bedrooms in Brickell", "show me the largest")
    largest = await say(service(), *search)
    cheapest = await say(service(), *search, "which one is the cheapest?")
    cheaper = await say(service(), *search, "is there anything cheaper?")
    assert cheapest.total_found == largest.total_found
    assert cheapest.results[0].listing.price == min(c.listing.price for c in cheapest.results)
    assert 0 < cheaper.total_found < largest.total_found


async def test_no_thanks_is_not_a_search() -> None:
    reply = await say(service(), "2 bedrooms in Brickell", "no, thank you")
    assert reply.message.content.startswith("You're welcome")
