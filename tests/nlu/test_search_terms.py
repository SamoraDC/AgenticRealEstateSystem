"""Filters read from sentences."""

import time

import pytest

from app.models import SearchCriteria
from app.nlu import fully_read, parse_search


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (
            "2 bedrooms in Brickell up to 3k",
            {"city": "Brickell", "min_bedrooms": 2, "max_bedrooms": 2, "max_price": 3000},
        ),
        (
            "I need a 2-bedroom apartment in Miami under $3000",
            {
                "city": "Miami",
                "min_bedrooms": 2,
                "max_bedrooms": 2,
                "max_price": 3000,
                "property_type": "Apartment",
            },
        ),
        (
            "looking for a studio in Wynwood up to 2,000",
            {"city": "Wynwood", "property_type": "Studio", "max_price": 2000},
        ),
        ("between 2 and 3 thousand", {"min_price": 2000, "max_price": 3000}),
        ("between $2,500 and $4k", {"min_price": 2500, "max_price": 4000}),
        ("$2000-$3000", {"min_price": 2000, "max_price": 3000}),
        ("starting at 5k", {"min_price": 5000}),
        ("my budget is 2,800", {"max_price": 2800}),
        ("at least 3 bedrooms and 2 bathrooms", {"min_bedrooms": 3, "min_bathrooms": 2}),
        ("3+ bedrooms", {"min_bedrooms": 3}),
        (
            "house that accepts dogs with a pool in Pinecrest",
            {"city": "Pinecrest", "property_type": "House", "amenities": ["pool"], "pets": "dog"},
        ),
        ("Miami Beach", {"city": "Miami Beach"}),
        ("South Beach or Brickell", {"city": "South Beach or Brickell"}),
        ("Wynwood or Brickell", {"city": "Wynwood or Brickell"}),
        # A neighborhood and where it is. Named apart, they are two places
        ("Brickell, Miami, FL", {"city": "Brickell"}),
        ("South Beach, Miami Beach", {"city": "South Beach"}),
        ("South Beach in Miami", {"city": "South Beach"}),
        ("downtown, Miami", {"city": "Downtown Miami"}),
        ("Brickell, Miami Beach", {"city": "Brickell or Miami Beach"}),
        ("I work in Brickell and any place in Miami is fine", {"city": "Brickell or Miami"}),
        (
            "studios in Wynwood under $2500",
            {"city": "Wynwood", "property_type": "Studio", "max_price": 2500},
        ),
        ("show me houses in Austin, TX", {"city": "Austin, TX", "property_type": "House"}),
        # A city may begin like a weekday or a month
        ("houses in Sunrise, FL", {"city": "Sunrise, FL", "property_type": "House"}),
        ("houses near Marathon", {"city": "Marathon", "property_type": "House"}),
        ("can I move in January?", {}),
        ("how much is it?", {}),
        ("is it 1,164 sq ft?", {}),
        ("Tuesday at 2pm", {}),
        ("12/28 at 10:30", {}),
        ("2 or 3 bedrooms", {"min_bedrooms": 2, "max_bedrooms": 3}),
        ("2-3 bedrooms", {"min_bedrooms": 2, "max_bedrooms": 3}),
        ("up to 2 bedrooms", {"max_bedrooms": 2}),
        ("2 bedrooms or more in Brickell", {"city": "Brickell", "min_bedrooms": 2}),
        ("one bedroom in Wynwood", {"city": "Wynwood", "min_bedrooms": 1, "max_bedrooms": 1}),
        (
            "2 bedrooms or more than 1,000 sq ft",
            {"min_bedrooms": 2, "max_bedrooms": 2, "min_square_footage": 1000},
        ),
        ("with an ocean view", {"amenities": ["ocean_view"]}),
        ("more than 100 m²", {"min_square_footage": 1076}),
        ("more than 100 square meters", {"min_square_footage": 1076}),
        ("up to 800 square feet", {"max_square_footage": 800}),
        ("500 feet from the beach", {}),
        # What the customer does not want is not a filter
        ("I don't need parking, but I want a pool", {"amenities": ["pool"]}),
        ("without a gym and with a pool", {"amenities": ["pool"]}),
        ("I don't have pets", {}),
        ("I don't want a studio", {}),
        ("I didn't like Wynwood, show me Brickell", {"city": "Brickell"}),
        ("no pets", {}),
        ("anywhere but Downtown", {}),
        ("anything but a studio in Wynwood", {"city": "Wynwood"}),
        ("remove the pool", {}),
        ("forget Brickell, show me Wynwood", {"city": "Wynwood"}),
        ("downtown with a gym", {"city": "Downtown Miami", "amenities": ["gym"]}),
        # Either of two types is no filter, and a studio has no bedroom to count
        ("an apartment or a house in Miami", {"city": "Miami"}),
        ("houses and apartments in Miami", {"city": "Miami"}),
        ("studio apartment in Wynwood", {"city": "Wynwood", "property_type": "Studio"}),
        ("1 bedroom studio in Wynwood", {"city": "Wynwood", "property_type": "Studio"}),
        # What the customer earns or pays today is not a budget
        ("I earn 8 thousand a month", {}),
        ("my income is 8000 a month", {}),
        ("I currently pay 3k and want something in Brickell", {"city": "Brickell"}),
        ("I pay up to 3 thousand", {"max_price": 3000}),
        ("I want to pay 3000", {"max_price": 3000}),
        ("make it 3000", {"max_price": 3000}),
        # Years, zip codes and fees
        ("moving in January 2027", {}),
        ("apartment in 33131", {"property_type": "Apartment"}),
        ("up to 3000 with fees included", {"max_price": 3000}),
        # "More than" is a minimum, and "no more than" is not
        ("no more than $4000 a month", {"max_price": 4000}),
        ("nothing over 3k in Brickell", {"city": "Brickell", "max_price": 3000}),
        ("I can't go over 3000", {"max_price": 3000}),
        ("I don't want to pay more than 3000 in Wynwood", {"city": "Wynwood", "max_price": 3000}),
        ("please don't show me anything above 3k", {"max_price": 3000}),
        ("no less than 1,000 sq ft", {"min_square_footage": 1000}),
        # For things that are counted, "more than 2" starts at 3
        ("more than 2 bedrooms", {"min_bedrooms": 3}),
        ("fewer than 3 bedrooms", {"max_bedrooms": 2}),
        ("no more than 2 bedrooms", {"max_bedrooms": 2}),
        ("more than one bathroom", {"min_bathrooms": 2}),
        ("at least a 2 bedroom", {"min_bedrooms": 2}),
        # The limit may come at the end
        ("3 bedrooms minimum", {"min_bedrooms": 3}),
        ("2 bedrooms max", {"max_bedrooms": 2}),
        ("2 bedrooms max 3000", {"min_bedrooms": 2, "max_bedrooms": 2, "max_price": 3000}),
        ("$2,000 or more", {"min_price": 2000}),
        ("$2,000 or less", {"max_price": 2000}),
        ("1,000 sq ft or more in Brickell", {"city": "Brickell", "min_square_footage": 1000}),
        ("bigger than 1200 square feet", {"min_square_footage": 1200}),
        # Two amounts are a range, and two years are not
        ("the rent should be 2,000 to 2,500", {"min_price": 2000, "max_price": 2500}),
        ("3k-4k in Brickell", {"city": "Brickell", "min_price": 3000, "max_price": 4000}),
        ("from 2026 to 2027", {}),
        ("zip codes 33131-33139", {}),
        # The way people write in the United States
        ("under 3,500/mo in Miami", {"city": "Miami", "max_price": 3500}),
        ("up to 6 grand", {"max_price": 6000}),
        ("3 bed 2.5 bath", {"min_bedrooms": 3, "max_bedrooms": 3, "min_bathrooms": 2.5}),
        ("2 bdrm w/ parking", {"min_bedrooms": 2, "max_bedrooms": 2, "amenities": ["parking"]}),
        ("w/d in unit", {"amenities": ["laundry"]}),
        ("a condo or an apartment in Brickell", {"city": "Brickell", "property_type": "Apartment"}),
        ("a studio or one bedroom in Wynwood", {"city": "Wynwood", "max_bedrooms": 1}),
    ],
)
def test_reads_filters(message: str, expected: dict) -> None:
    found = parse_search(message)
    assert found == expected
    SearchCriteria(**found)  # the names and values are valid criteria


@pytest.mark.parametrize(
    "message",
    [
        "Hi, I'm looking for a 2 bedroom apartment in Brickell up to 6 thousand dollars",
        "Hi, I'm looking for a 2 bedroom apartment in Brickell under $6000",
        "I\u2019m looking for a studio in Wynwood",  # the apostrophe that phones write
        "I want a studio in Wynwood for less than 2500",
        "Good afternoon! I'm looking for a house with a pool in Coral Gables",
        "I need 3 bedrooms or more in Miami Beach, I have a dog",
        "do you have any apartment in Brickell with 1 bedroom?",
        "do you have any condos in Miami Beach that allow dogs?",
        "2 bedrooms, 2 bathrooms, Brickell, maximum 5k a month",
        "we want a 3 bedroom house in Austin, TX",
        "2 or 3 bedrooms in Miami Beach, Brickell or Wynwood",
        "my budget is $2,000",
        "our budget is 4k",
        "I'd like a loft in Wynwood for my dog",
        "I want to live in Brickell with my cat, up to 3k",
        "Hi there, could you help me find a condo in Aventura? We have two dogs",
        "between 2k and 3k in Brickell",
        "1 bed 1 bath in Doral, pets ok",
        "Hi! A 2 bedroom in Brickell, Miami, no more than $6,000/mo, and I have a small dog",
        "I need a 2 bedroom in Wynwood, no more than 3,500/mo",
        "1 bedroom or studio in Wynwood",
    ],
)
def test_knows_when_it_understood_every_word(message: str) -> None:
    assert fully_read(message)


@pytest.mark.parametrize(
    "message",
    [
        "I make 8k a month, I want something in Brickell",
        "I work in Brickell and want to live nearby",
        "I live in Brickell and want a studio in Wynwood",
        "I rent a studio in Wynwood",
        "I live in a 3 bedroom and want to downsize",
        "my dog died, I want a studio in Brickell",
        "preferably with a pool, in Brickell",
        "with a pool if possible",
        "I don't want a house in Brickell",
        "up to 6k, but 5k would be ideal",
        "I'm leaving Brickell, I want to live in Wynwood",
        "I want to pay at most 9 thousand euros in Brickell",
        "does the second one cost 4k?",
        "I don't mind paying more than 3000 in Brickell",
        "it is not worth more than 3000 in Brickell",
        # The filters cannot say "either of them"
        "a loft or a house in Wynwood",
        "with a pool or a gym in Brickell",
        # One home that is already on the screen, or the home of the customer
        "I want the one with 2 bedrooms",
        "the condo in Brickell",
        "I want to rent out my apartment in Brickell",
        "I have a house in Miami to rent",
    ],
)
def test_knows_when_other_words_may_change_the_meaning(message: str) -> None:
    assert not fully_read(message)


@pytest.mark.parametrize("digits", ["9" * 400, "1" + ",000" * 200, "1." * 300])
def test_a_wall_of_digits_is_not_an_amount(digits: str) -> None:
    for sentence in (
        digits,
        f"up to {digits}",
        f"between $2,000 and ${digits}",
        f"over {digits} m2",
    ):
        assert max(parse_search(sentence).values(), default=0) <= 2000


def test_a_message_that_repeats_itself_is_read_at_once() -> None:
    pieces = ["do you have ", "a ", "hi ", "2 bedrooms or more ", "house or ", "I make 1000 ", "in Brickell "]  # fmt: skip
    start = time.perf_counter()
    for piece in pieces:
        fully_read((piece * 1000)[:1990] + " xyz")
    assert time.perf_counter() - start < 2


def test_cents_do_not_change_an_amount() -> None:
    assert parse_search("up to $3,500.50")["max_price"] == 3500
