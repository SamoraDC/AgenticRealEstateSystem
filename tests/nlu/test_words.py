"""The agents speak only English, and this is how a wrong answer is noticed."""

import pytest

from app.nlu import in_english, plain


@pytest.mark.parametrize(
    "text",
    [
        "I found 3 options in Brickell. The first one is the cheapest.",
        "Small pets are allowed. The size limit is not in the listing.",
        "Sure! Which area do you prefer?",
        "Brickell, Coconut Grove, Wynwood.",  # names belong to no language
        "Option 2: 5466 Indian Creek Dr, Miami Beach, FL 33112, $3,500, pool, gym, 2 bedrooms.",
        "",
    ],
)
def test_knows_english(text: str) -> None:
    assert in_english(text)


@pytest.mark.parametrize(
    "text",
    [
        "Lorem ipsum dolor sit amet, consectetur adipiscing elit.",
        "Lorem ipsum dolor sit amet: Miami Beach, FL 33112, sed do eiusmod tempor incididunt.",
    ],
)
def test_knows_what_is_not_english(text: str) -> None:
    assert not in_english(text)


def test_plain_text_is_easy_to_compare() -> None:
    assert plain("  I\u2019m  looking for a CAF\u00c9 ") == "i'm looking for a cafe"
