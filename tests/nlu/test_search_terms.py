"""Filters read from sentences in the three languages of the product."""

import pytest

from app.models import SearchCriteria
from app.nlu import parse_search


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (
            "2 quartos em Brickell até 3 mil",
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
            "busco un estudio en Wynwood hasta 2.000",
            {"city": "Wynwood", "property_type": "Studio", "max_price": 2000},
        ),
        ("entre 2 e 3 mil", {"min_price": 2000, "max_price": 3000}),
        ("between $2,500 and $4k", {"min_price": 2500, "max_price": 4000}),
        ("a partir de 5 mil", {"min_price": 5000}),
        ("meu orçamento é de 2.800", {"max_price": 2800}),
        ("pelo menos 3 quartos e 2 banheiros", {"min_bedrooms": 3, "min_bathrooms": 2}),
        ("3+ bedrooms", {"min_bedrooms": 3}),
        (
            "casa que aceita cachorro com piscina em Pinecrest",
            {"city": "Pinecrest", "property_type": "House", "amenities": ["pool"], "pets": "dog"},
        ),
        ("Miami Beach", {"city": "Miami Beach"}),
        ("South Beach ou Brickell", {"city": "South Beach, Brickell"}),
        (
            "studios in Wynwood under $2500",
            {"city": "Wynwood", "property_type": "Studio", "max_price": 2500},
        ),
        ("show me houses in Austin, TX", {"city": "Austin, TX", "property_type": "House"}),
        ("casas em São Paulo", {"city": "São Paulo", "property_type": "House"}),
        ("posso mudar em Janeiro?", {}),
        ("quanto custa?", {}),
        ("is it 1,164 sq ft?", {}),
        ("terça às 14h", {}),
        ("dia 28/12 às 10:30", {}),
    ],
)
def test_reads_filters(message: str, expected: dict) -> None:
    found = parse_search(message)
    assert found == expected
    SearchCriteria(**found)  # the names and values are valid criteria
