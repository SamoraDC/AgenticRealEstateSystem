"""Filters read from sentences in the three languages of the product."""

import time

import pytest

from app.models import SearchCriteria
from app.nlu import fully_read, parse_search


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
        ("$2000-$3000", {"min_price": 2000, "max_price": 3000}),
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
        ("2 ou 3 quartos", {"min_bedrooms": 2, "max_bedrooms": 3}),
        ("2-3 bedrooms", {"min_bedrooms": 2, "max_bedrooms": 3}),
        ("até 2 quartos", {"max_bedrooms": 2}),
        ("2 quartos ou mais em Brickell", {"city": "Brickell", "min_bedrooms": 2}),
        ("3 bedrooms or more", {"min_bedrooms": 3}),
        ("2 habitaciones o más", {"min_bedrooms": 2}),
        (
            "2 quartos ou mais de 100 m²",
            {"min_bedrooms": 2, "max_bedrooms": 2, "min_square_footage": 1076},
        ),
        ("quarto e sala em Wynwood", {"city": "Wynwood", "min_bedrooms": 1, "max_bedrooms": 1}),
        ("com vista mar", {"amenities": ["ocean_view"]}),
        ("mais de 100 m²", {"min_square_footage": 1076}),
        ("até 800 sq ft", {"max_square_footage": 800}),
        ("a 500 metros da praia", {}),
        # What the customer does not want is not a filter
        ("não preciso de garagem, mas quero piscina", {"amenities": ["pool"]}),
        ("sem academia e com piscina", {"amenities": ["pool"]}),
        ("I don't have pets", {}),
        ("não quero studio", {}),
        ("no pets", {}),
        ("no centro com academia", {"amenities": ["gym"]}),
        # Either of two types is no filter, and a studio has no bedroom to count
        ("um apartamento ou uma casa em Miami", {"city": "Miami"}),
        ("casas e apartamentos em Miami", {"city": "Miami"}),
        ("studio apartment in Wynwood", {"city": "Wynwood", "property_type": "Studio"}),
        ("studio de 1 quarto em Wynwood", {"city": "Wynwood", "property_type": "Studio"}),
        # What the customer earns or pays today is not a budget
        ("ganho 8 mil por mês", {}),
        ("my income is 8000 a month", {}),
        ("hoje pago 3 mil e quero algo em Brickell", {"city": "Brickell"}),
        ("pago até 3 mil", {"max_price": 3000}),
        ("I want to pay 3000", {"max_price": 3000}),
        ("make it 3000", {"max_price": 3000}),
        # Years, zip codes and the condominium fee
        ("mudança em janeiro de 2027", {}),
        ("apartamento no 33131", {"property_type": "Apartment"}),
        ("até 3000 com condomínio incluso", {"max_price": 3000}),
        ("na casa dos 3 mil", {"max_price": 3000}),
    ],
)
def test_reads_filters(message: str, expected: dict) -> None:
    found = parse_search(message)
    assert found == expected
    SearchCriteria(**found)  # the names and values are valid criteria


@pytest.mark.parametrize(
    "message",
    [
        "Oi, procuro um apartamento de 2 quartos em Brickell até 6 mil dólares",
        "quero um studio em Wynwood por menos de 2500",
        "Boa tarde! Estou procurando uma casa com piscina em Coral Gables",
        "preciso de 3 quartos ou mais em Miami Beach, tenho um cachorro",
        "tem algum apartamento em Brickell com 1 quarto?",
        "2 quartos, 2 banheiros, Brickell, máximo 5 mil por mês",
        "Hi, I'm looking for a 2 bedroom apartment in Brickell under $6000",
        "I\u2019m looking for a studio in Wynwood",  # the apostrophe that phones write
        "do you have any condos in Miami Beach that allow dogs?",
        "we want a 3 bedroom house in Austin, TX",
        "2 ou 3 quartos em Miami Beach, Brickell ou Wynwood",
        "my budget is $2,000",
        "meu orçamento é de 4 mil",
        "I'd like a loft in Wynwood for my dog",
        "Hola, busco un apartamento de 2 habitaciones en Brickell hasta 6 mil dólares",
        "¿Tienen departamentos en Miami Beach de 1 habitación?",
        "necesito una casa con piscina en Coral Gables, tengo un perro",
    ],
)
def test_knows_when_it_understood_every_word(message: str) -> None:
    assert fully_read(message)


@pytest.mark.parametrize(
    "message",
    [
        "ganho 8 mil por mês, quero algo em Brickell",
        "trabalho em Brickell e quero morar perto",
        "I live in a 3 bedroom and want to downsize",
        "meu cachorro morreu, quero um studio em Brickell",
        "de preferência com piscina, em Brickell",
        "se tiver piscina melhor",
        "não quero casa em Brickell",
        "até 6 mil, mas o ideal seria 5 mil",
        "vou sair de Brickell, quero morar em Wynwood",
        "quero gastar no máximo 9 mil reais em Brickell",
        "o segundo custa 4 mil?",
        # The filters cannot say "either of them"
        "1 quarto ou studio em Wynwood",
        "com piscina ou academia em Brickell",
        # One home that is already on the screen, or the home of the customer
        "quero o de 2 quartos",
        "the condo in Brickell",
        "quero alugar meu apartamento em Brickell",
        "tenho uma casa em Miami para alugar",
    ],
)
def test_knows_when_other_words_may_change_the_meaning(message: str) -> None:
    assert not fully_read(message)


@pytest.mark.parametrize("digits", ["9" * 400, "1" + ",000" * 200, "1." * 300])
def test_a_wall_of_digits_is_not_an_amount(digits: str) -> None:
    for sentence in (digits, f"até {digits}", f"between $2,000 and ${digits}", f"até {digits} m2"):
        assert max(parse_search(sentence).values(), default=0) <= 2000


def test_a_message_that_repeats_itself_is_read_at_once() -> None:
    pieces = ["tem ", "a ", "oi ", "2 quartos ou mais ", "casa ou ", "ganho 1000 ", "em Brickell "]
    start = time.perf_counter()
    for piece in pieces:
        fully_read((piece * 1000)[:1990] + " xyz")
    assert time.perf_counter() - start < 2


def test_cents_do_not_change_an_amount() -> None:
    assert parse_search("up to $3,500.50")["max_price"] == 3500
