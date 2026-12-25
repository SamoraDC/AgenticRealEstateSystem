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
    ("quero ver casas em Doral", "search"),
    ("tem outras opções com piscina?", "search"),
    ("tem apartamento com varanda em Brickell?", "search"),
    ("show me the houses in Pinecrest", "search"),
    ("casa 2 tem piscina?", "listing"),
    ("quero visitar a segunda", "visit"),
    ("I want to change my visit to monday", "visit"),
    ("tem outro parecido?", "search"),
    ("algo parecido em Doral", "search"),
    ("quero ver outros imóveis", "search"),
    ("show me other listings", "search"),
    ("anything similar?", "search"),
    ("is there another place like this?", "search"),
    ("¿hay algo similar?", "search"),
    # Nothing but filters, with a place or a rent among them
    ("studios em New York, NY", "search"),
    ("2 quartos em Brickell", "search"),
    ("apartamento 2 quartos até 3000", "search"),
    ("casa 3 dormitórios em Coral Gables", "search"),
    ("Apartamentos em Doral com piscina e academia, até US$ 4.000 por mês", "search"),
    ("Brickell ou Downtown até 3 mil, que aceite cachorro", "search"),
    ("apartment 2 bedrooms under 3000", "search"),
    ("2 bedrooms in Brickell with a pool", "search"),
    ("apartments in Austin, TX?", "search"),
    ("casas en Doral con piscina", "search"),
    ("un estudio en Wynwood hasta 2.500 al mes", "search"),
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
    # A number that counts something is not the number of a result
    "house 3 bed 2 bath",
    "casa 2 andares com quintal",
    "casa 10 minutos da praia",
    # The first floor and the first month are not the first listing
    "é no primeiro andar?",
    "é do segundo andar?",
    "está en la primera planta?",
    "¿es el primer piso?",
    "o primeiro mês é grátis?",
    "posso pagar no primeiro dia do mês?",
    "o segundo quarto é grande?",
    # A question about one home is not a search for others
    "tem lavanderia no apartamento ou no prédio?",
    "tem piscina no apartamento com varanda?",
    "tem ar-condicionado na casa em todos os quartos?",
    "I need to know if the apartment comes with parking",
    "I want to rent this apartment for 6 months",
    "quero alugar esse apartamento por 6 meses",
    "quiero saber si la casa viene con muebles",
    "quero conhecer melhor o bairro",
    # A comparison is about the listing on screen
    "é mais caro que outros imóveis?",
    "compare com outros imóveis",
    "is it more expensive than other listings?",
    "¿es más caro que otros inmuebles?",
    "o preço é parecido com o dos vizinhos?",
    # Filters and something else, or filters that may describe the home on the screen
    "studio em Brickell fica perto do metrô?",
    "apartamento em Brickell, sexta às 10h",
    "o studio em Brickell",
    "a casa em Doral",
    "a de Brickell com 2 quartos",
    "apartamento 1203",
    "3000 com garagem?",
    "2 quartos por 3000?",
    "aceita cachorro em Brickell?",
    "apartamento em que andar?",
    "2 quartos com piscina",
    "com piscina e academia?",
    "até 3000",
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
        ("quero visitar a segunda opção", 2),
        ("quero visitar a segunda às 10h", 2),
        ("me fale sobre a segunda", 2),
        ("segunda-feira", None),
        ("el primer apartamento", 1),
        ("o primeiro tem garagem?", 1),
        ("opção 2 amanhã às 10h", 2),
        ("casa nº 3", 3),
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
