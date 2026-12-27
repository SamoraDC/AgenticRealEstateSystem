"""The router trusts these rules without asking a model, so precision matters most."""

import pytest

from app.nlu import read_intent, result_reference

CLEAR = [
    ("I want to schedule a visit", "visit"),
    ("Can I visit tomorrow?", "visit"),
    ("what are the available times for a visit?", "visit"),
    ("when can I see the apartment?", "visit"),
    ("I'd like to schedule a viewing", "visit"),
    ("When can I visit?", "visit"),
    ("can we book a tour for monday", "visit"),
    ("I want to visit it on Monday", "visit"),
    ("I'd love to see it in person", "visit"),
    ("when can I go see it?", "visit"),
    ("can I see it tomorrow?", "visit"),
    ("I'd like to go see it", "visit"),
    ("I'm looking for a 2 bedroom apartment in Brickell", "search"),
    ("do you have a cheaper apartment in the same area?", "search"),
    ("show me houses in Pinecrest", "search"),
    ("I'm looking for a condo in Miami Beach", "search"),
    ("show me studios under $2000", "search"),
    ("something cheaper", "search"),
    ("I need an apartment in Wynwood", "search"),
    ("tell me more about option 2", "listing"),
    ("tell me about the first one", "listing"),
    ("I liked the second one", "listing"),
    ("#3", "listing"),
    ("I want to see houses in Doral", "search"),
    ("are there other options with a pool?", "search"),
    ("do you have an apartment with a balcony in Brickell?", "search"),
    ("show me the houses in Pinecrest", "search"),
    ("does house 2 have a pool?", "listing"),
    ("I want to visit the second one", "visit"),
    ("I want to change my visit to monday", "visit"),
    ("something similar in Doral", "search"),
    ("I want to see other homes", "search"),
    ("show me other listings", "search"),
    ("anything similar?", "search"),
    ("is there another place like this?", "search"),
    ("let's start over", "search"),
    ("what else do you have?", "search"),
    ("I want to see more options", "search"),
    ("do you have anything bigger?", "search"),
    ("do you have anything with a yard?", "search"),
    ("show me something in Wynwood", "search"),
    # Nothing but filters, with a place or a rent among them
    ("studios in New York, NY", "search"),
    ("2 bedrooms in Brickell", "search"),
    ("2 bedroom apartment up to 3000", "search"),
    ("3 bedroom house in Coral Gables", "search"),
    ("Apartments in Doral with a pool and a gym, up to $4,000 a month", "search"),
    ("Brickell or Downtown up to 3k, dogs allowed", "search"),
    ("apartment 2 bedrooms under 3000", "search"),
    ("2 bedrooms in Brickell with a pool", "search"),
    ("apartments in Austin, TX?", "search"),
    ("houses in Doral with a pool", "search"),
    ("a studio in Wynwood up to 2,500 per month", "search"),
]

UNCLEAR = [
    "Hello, how are you?",
    "Miami",
    "how much is the rent?",
    "does it have a pool?",
    "are dogs allowed?",
    "What amenities does it have?",
    "Is the price fair?",
    "can I bring my dog?",
    "does the building have quiet hours?",
    "how many bedrooms does it have?",
    "does it include water and gas?",
    "monday at 10am",
    "on monday",
    "tuesday at 2pm works",
    "thank you!",
    "yes",
    "Is there a pool?",
    "is there a place for my car?",
    "it has 2 bathrooms",
    "my first apartment was tiny",
    "I don't want to visit yet, I only have some questions",
    "I don't want to schedule a visit yet",
    "I didn't like option 2",
    "I haven't seen the first one",
    # A number that counts something is not the number of a result
    "house 3 bed 2 bath",
    "house 2 floors with a yard",
    "house 10 minutes from the beach",
    # The first floor and the first month are not the first listing
    "is it on the first floor?",
    "is it on the second floor?",
    "is the first month free?",
    "can I pay on the first day of the month?",
    "is the rent due on the first?",
    "is the second bedroom big?",
    # A question about one home is not a search for others
    "is there laundry in the apartment or in the building?",
    "is there a pool in the apartment with the balcony?",
    "is there air conditioning in the house in every bedroom?",
    "I need to know if the apartment comes with parking",
    "is there anything else I should know?",
    "I need something in writing",
    "do you have more photos?",
    "can I see it on the map?",
    "I want to rent this apartment for 6 months",
    "I want to know if the house comes with furniture",
    "I want to know the neighborhood better",
    # A comparison is about the listing on screen
    "is it more expensive than other listings?",
    "is it more expensive than the other listings?",
    "compare it with other listings",
    "is the rent similar to what the neighbors pay?",
    # Filters and something else, or filters that may describe the home on the screen
    "is a studio in Brickell close to the metro?",
    "apartment in Brickell, friday at 10am",
    "the studio in Brickell",
    "the house in Doral",
    "the one in Brickell with 2 bedrooms",
    "apartment 1203",
    "3000 with parking?",
    "2 bedrooms for 3000?",
    "do they accept dogs in Brickell?",
    "apartment on which floor?",
    "2 bedrooms with a pool",
    "with a pool and a gym?",
    "up to 3000",
]


@pytest.mark.parametrize(("message", "expected"), CLEAR)
def test_recognizes_clear_requests(message: str, expected: str) -> None:
    assert read_intent(message) == expected


@pytest.mark.parametrize("message", UNCLEAR)
def test_stays_silent_when_in_doubt(message: str) -> None:
    assert read_intent(message) is None


@pytest.mark.parametrize(
    ("message", "number"),
    [
        ("option 2", 2),
        ("option #4", 4),
        ("the first one", 1),
        ("the second one", 2),
        ("I prefer the third", 3),
        ("what about the fifth option?", 5),
        ("does it have 2 bedrooms?", None),
        ("on monday at 10am", None),
        ("the fourth floor", None),
        ("on the first", None),
        ("I want to visit the second one at 10am", 2),
        ("the first apartment", 1),
        ("does the first one have parking?", 1),
        ("option 2 tomorrow at 10am", 2),
        ("house no. 3", 3),
    ],
)
def test_reads_result_numbers(message: str, number: int | None) -> None:
    assert result_reference(message) == number


@pytest.mark.parametrize(
    "text", ["cancel my visit", "when is my visit?", "can you move my appointment?"]
)
def test_a_requested_visit_belongs_to_scheduling(text: str) -> None:
    assert read_intent(text) == "visit"
