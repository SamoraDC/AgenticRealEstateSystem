"""The language of the conversation changes only when the customer really changes it."""

import pytest

from app.nlu import follow_language


@pytest.mark.parametrize(
    ("message", "current", "expected"),
    [
        ("quero um apartamento", "en", "pt"),
        ("busco apartamento con piscina", "en", "es"),
        ("I want a house with a pool", "pt", "en"),
        ("2 quartos em Brickell", "en", "pt"),
        ("no, gracias", "en", "es"),
        ("Mike, can you help me?", "pt", "en"),
        ("ok", "pt", "pt"),
        ("Brickell", "pt", "pt"),
        ("condo", "es", "es"),
        ("as soon as possible", "en", "en"),
        ("Las Olas", "en", "en"),
        ("las olas", "en", "en"),
        ("apartments in Los Angeles", "en", "en"),
    ],
)
def test_follows_the_customer(message: str, current, expected) -> None:
    assert follow_language(message, current) == expected
