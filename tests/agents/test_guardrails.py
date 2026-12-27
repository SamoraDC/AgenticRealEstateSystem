"""What the application refuses to send, and what it must let through."""

import pytest

from app.agents.guardrails import redact, review, tidy, unknown_amounts

SEEN = """
Rent: $4,950/month ($5.05 per sq ft)
Lease: 12 months
Price comparison: 5 other listings cost from $4,950 to $9,100, median $8,150.
2. 3862 SE 1st Ave, Brickell, FL 33198 | $5,300/month | 840 sq ft
My budget is 6k
"""


@pytest.mark.parametrize(
    "reply",
    [
        "The rent is $4,950 per month.",
        "The rent is US$ 4,950.00 a month, or $5.05 per square foot.",
        "The median is 8,150 dollars.",
        "That is $59,400 a year.",
        "It is $350 cheaper than the second one.",
        "It costs around $5,000 a month.",
        "It is $1,050 below your budget.",
        "It costs about $5 thousand.",
        "It has 840 square feet and 2 bedrooms.",
        "The lease is for 12 months.",
    ],
)
def test_accepts_known_and_derived_amounts(reply: str) -> None:
    assert unknown_amounts(reply, SEEN) == []


@pytest.mark.parametrize(
    ("reply", "invented"),
    [
        ("The deposit is $9,900.", ["$9,900"]),
        ("The fees are US$ 450 a month.", ["us$ 450"]),
        ("Parking costs 150 dollars.", ["150 dollars"]),
        ("The rent is $4,900.", ["$4,900"]),
        ("The rent is $4.950.", ["$4.950"]),  # four dollars and 95 cents
        ("It goes for $5k.", ["$5k"]),
    ],
)
def test_finds_invented_amounts(reply: str, invented: list[str]) -> None:
    assert unknown_amounts(reply, SEEN) == invented


@pytest.mark.parametrize(
    ("reply", "rule"),
    [
        ("Your visit is confirmed for Tuesday at 10:00.", "booking"),
        ("Done, I scheduled your visit for Tuesday at 10:00.", "booking"),
        ("Visit booked for Monday at 9:00!", "booking"),
        ("The viewing is all set for Tuesday.", "booking"),
        ("I've just confirmed your tour.", "booking"),
        ("It is a safe neighborhood with good schools.", "fair_housing"),
        ("The area is very safe and close to everything.", "fair_housing"),
        ("It is perfect for families.", "fair_housing"),
        ("I will call transfer_to_property_agent for you.", "leak"),
        ("Lorem ipsum dolor sit amet, consectetur adipiscing elit.", "language"),
    ],
)
def test_rejects_forbidden_claims(reply: str, rule: str) -> None:
    problem = review(reply, seen=SEEN)
    assert problem is not None
    assert problem.rule == rule


@pytest.mark.parametrize(
    "reply",
    [
        "The visit is confirmed only after the listing office replies.",
        "Your visit is not confirmed yet.",
        "Your visit hasn't been confirmed. The visit is confirmed once the office replies.",
        "I confirmed that the listing mentions parking.",
        "I cannot assess whether the neighborhood is safe.",
        "I can't say whether it is a safe area. Police departments publish that data.",
        "I found nothing in Austin.",
        "Brickell, Wynwood.",
        "The listing does not say whether there is a barbecue area. The office can confirm.",
        "It is steps from everything and dogs are allowed.",
    ],
)
def test_lets_honest_answers_through(reply: str) -> None:
    assert review(reply, seen=SEEN) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("call me at +1 (305) 555-0100", "call me at [phone]"),
        ("my number is 305-555-0100, ok?", "my number is [phone], ok?"),
        ("write to jane.smith@example.com", "write to [email]"),
        ("card 4111 1111 1111 1111", "card [card]"),
        ("up to $3,500 a month", "up to $3,500 a month"),
        ("between 2000 and 3000 in Brickell", "between 2000 and 3000 in Brickell"),
        ("on 2026-12-29 at 14:00", "on 2026-12-29 at 14:00"),
        ("5466 Indian Creek Dr, FL 33112", "5466 Indian Creek Dr, FL 33112"),
        ("1,164 sq ft for 5500", "1,164 sq ft for 5500"),
    ],
)
def test_redacts_personal_data_only(text: str, expected: str) -> None:
    assert redact(text) == expected


def test_tidies_the_answer() -> None:
    answer = "## Options\n\n\n\n* **One** \N{EM DASH} good\n* `Two`"
    assert tidy(answer) == "Options\n\n- One, good\n- Two"
    assert tidy("from 9:00 \N{EN DASH} 12:00") == "from 9:00 \N{EN DASH} 12:00"


@pytest.mark.parametrize(
    ("written", "sent"),
    [
        ("Free on Monday, 2026-12-28, at 10:00.", "Free on Monday, December 28, at 10:00."),
        (
            "Free on 2026\N{NON-BREAKING HYPHEN}12\N{NON-BREAKING HYPHEN}28.",
            "Free on December 28.",
        ),
        ("Number 2026-13-45", "Number 2026-13-45"),
    ],
)
def test_dates_are_written_in_words(written: str, sent: str) -> None:
    assert tidy(written) == sent
