"""The router trusts these rules without asking a model, so precision matters most."""

import pytest

from app.nlu import read_intent, result_reference

CLEAR = [
    ("Quero agendar uma visita", "visit"),
    ("Posso visitar amanhã?", "visit"),
    ("quais horários disponíveis para visita?", "visit"),
    ("quando posso conhecer o apartamento?", "visit"),
    ("I'd like to schedule a viewing", "visit"),
    ("When can I visit?", "visit"),
    ("can we book a tour for monday", "visit"),
    ("quiero visitarlo el lunes", "visit"),
    ("me gustaría programar una visita", "visit"),
    ("procuro um apartamento de 2 quartos em Brickell", "search"),
    ("tem outro apartamento mais barato na mesma região?", "search"),
    ("me mostra casas em Pinecrest", "search"),
    ("I'm looking for a condo in Miami Beach", "search"),
    ("show me studios under $2000", "search"),
    ("something cheaper", "search"),
    ("busco un apartamento en Wynwood", "search"),
    ("fale mais sobre a opção 2", "listing"),
    ("tell me about the first one", "listing"),
    ("me interesó el segundo", "listing"),
    ("#3", "listing"),
]

UNCLEAR = [
    "Olá, tudo bem?",
    "Miami",
    "quanto é o aluguel?",
    "tem piscina?",
    "aceita cachorro?",
    "What amenities does it have?",
    "Is the price fair?",
    "posso levar meu cachorro?",
    "o prédio tem horário de silêncio?",
    "how many bedrooms does it have?",
    "¿incluye agua y gas?",
    "segunda às 10h",
    "na segunda",
    "tuesday at 2pm works",
    "obrigado!",
    "sim",
    "quantos quartos tem?",
    "Is there a pool?",
    "tem 2 banheiros",
    "my first apartment was tiny",
    "não quero visitar ainda, só tirar dúvidas",
    "I don't want to schedule a visit yet",
]


@pytest.mark.parametrize(("message", "expected"), CLEAR)
def test_recognises_clear_requests(message: str, expected: str) -> None:
    assert read_intent(message) == expected


@pytest.mark.parametrize("message", UNCLEAR)
def test_stays_silent_when_in_doubt(message: str) -> None:
    assert read_intent(message) is None


@pytest.mark.parametrize(
    ("message", "number"),
    [
        ("opção 2", 2),
        ("option #4", 4),
        ("a primeira", 1),
        ("the second one", 2),
        ("el tercero", 3),
        ("tem 2 quartos?", None),
        ("na segunda às 10h", None),
        ("quarto andar", None),
    ],
)
def test_reads_result_numbers(message: str, number: int | None) -> None:
    assert result_reference(message) == number


@pytest.mark.parametrize(
    "text",
    ["cancelar minha visita", "quando é minha visita?", "when is my visit?", "cambiar la cita"],
)
def test_a_requested_visit_belongs_to_scheduling(text: str) -> None:
    assert read_intent(text) == "visit"
