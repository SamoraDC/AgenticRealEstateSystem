"""What the customer reads when no model answers. Today is Friday, December 25, 2026."""

import pytest

from app.data import DataSourceUnavailable, LocalCatalogue, UnsupportedSearch
from app.models import SearchCriteria
from app.nlu import plain
from app.offline.search import describe_filters
from tests.support import QuietCatalogue, service


async def ask(
    message: str, language: str = "pt", listing: str = "prop_010", agent="property_agent"
):
    """Open a chat about a listing, ask one thing and return the reply."""
    chat = service()
    start = await chat.start(mode="mock", language=language, agent=agent, property_id=listing)
    return await chat.chat(start.session_id, message)


@pytest.mark.parametrize(
    ("message", "language", "expected", "unexpected"),
    [
        # A word that also means something else
        ("precisa de seguro fiança?", "pt", "se algum seguro e exigido.", "nao posso avaliar"),
        ("é um bairro seguro?", "pt", "nao posso avaliar", "seguro e exigido"),
        ("¿necesito seguro de alquiler?", "es", "seguro", "us$"),
        ("quanto fica com condomínio?", "pt", "us$ 8.150", "caucao"),
        ("tem luz natural?", "pt", "luz natural", "conta"),
        ("posso mudar em janeiro?", "pt", "disponivel agora", "nao informa"),
        ("posso mudar a cor da parede?", "pt", "mudancas no imovel", "disponivel agora"),
        # What the listing does not say has a name
        ("tem elevador?", "pt", "o anuncio nao informa se ha elevador", "aluguel"),
        (
            "is it furnished?",
            "en",
            "the listing does not mention whether it is furnished",
            "deposit",
        ),
        ("qual o valor da caução?", "pt", "nao informa o valor da caucao", "aluguel"),
        ("quantas vagas?", "pt", "nao informa quantas vagas", "caucao"),
        ("em que andar fica e pode fumar?", "pt", "o andar e as regras sobre fumar", "aluguel"),
        # What it does say is answered
        ("tem ar-condicionado?", "pt", "sim, tem ar-condicionado", "nao"),
        ("does it have air conditioning?", "en", "mentions air conditioning", "not"),
        ("quanto custa?", "pt", "o aluguel e de us$ 8.150 por mes", "nao informa"),
        ("quem anuncia?", "pt", "nao traz contato", "nao entendi"),
        ("who is the landlord?", "en", "has no contact", "did not understand"),
        ("¿quién lo alquila?", "es", "no trae contacto", "us$"),
        # When nothing was understood, it says so
        ("xyz?", "pt", "nao entendi", "us$"),
        ("does it come with a robot?", "en", "did not understand", "$"),
        ("bom dia", "pt", "ola", "us$"),
        ("fale mais sobre o imóvel em 9591 Washington Ave", "pt", "sobre o condo em 9591", "nao"),
    ],
)
async def test_emma_answers_what_was_asked(message, language, expected, unexpected) -> None:
    reply = await ask(message, language)
    assert reply.agent_name == "Emma"
    answer = plain(reply.message.content)
    assert expected in answer
    assert unexpected not in answer


async def test_emma_quotes_the_advertiser_before_saying_that_it_is_not_informed() -> None:
    reply = await ask("fica perto do metrô?", listing="prop_001")
    assert 'O anúncio diz: "Close to public transportation."' in reply.message.content


@pytest.mark.parametrize(
    ("message", "language"),
    [("tem outro parecido?", "pt"), ("anything similar?", "en"), ("¿hay algo similar?", "es")],
)
async def test_similar_listings_are_a_search(message, language) -> None:
    reply = await ask(message, language)
    assert reply.agent_name == "Alex"
    assert reply.results
    # South Beach is part of Miami Beach
    assert {card.listing.city for card in reply.results} <= {"Miami Beach", "South Beach"}
    assert all(card.listing.bedrooms == 1 for card in reply.results)


async def test_mike_passes_questions_about_the_home_to_emma() -> None:
    reply = await ask("tem elevador?", agent="scheduling_agent")
    assert reply.agent_name == "Emma"
    assert "elevador" in reply.message.content


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("pt", "segunda-feira (28/12), terça-feira (29/12) e quarta-feira (30/12)"),
        ("en", "Monday (12/28), Tuesday (12/29) and Wednesday (12/30)"),
        ("es", "lunes (28/12), martes (29/12) y miércoles (30/12)"),
    ],
)
async def test_a_list_of_days_is_easy_to_read(language, expected) -> None:
    chat = service()
    start = await chat.start(
        mode="mock", language=language, agent="scheduling_agent", property_id="prop_010"
    )
    assert expected in start.message.content
    assert expected in (await chat.chat(start.session_id, "?")).message.content


@pytest.mark.parametrize(
    ("message", "expected", "unexpected"),
    [
        ("não posso na terça às 10h", "Qual dia e hora", "formulário"),
        (
            "terça não dá, pode ser quarta às 14h?",
            "quarta-feira, 30 de dezembro, às 14:00",
            "terça",
        ),
        ("terça a partir das 15h", "15:00, 16:00 e 17:00", "14:00"),
        ("terça entre 10h e 12h", "10:00 e 11:00", "12:00"),
    ],
)
async def test_mike_offers_only_what_suits(message, expected, unexpected) -> None:
    content = (await ask(message, agent="scheduling_agent")).message.content
    assert expected in content
    assert unexpected not in content


@pytest.mark.parametrize("greeting", ["Oi!", "Hello", "Buenos días"])
async def test_a_greeting_is_answered_with_a_greeting(greeting) -> None:
    language = {"Oi!": "pt", "Hello": "en", "Buenos días": "es"}[greeting]
    reply = await ask(greeting, language)
    assert plain(reply.message.content).split("!")[0] in ("ola", "hello", "hola")


@pytest.mark.parametrize(
    ("filters", "language", "expected"),
    [
        ({"min_bedrooms": 2, "max_bedrooms": 2}, "pt", "com 2 quartos"),
        ({"min_bedrooms": 1, "max_bedrooms": 1}, "es", "con 1 habitación"),
        ({"min_bedrooms": 2, "max_bedrooms": 3}, "pt", "com 2 a 3 quartos"),
        ({"max_bedrooms": 2}, "en", "with up to 2 bedrooms"),
        ({"min_bedrooms": 3}, "pt", "com 3 ou mais quartos"),
        ({"min_bathrooms": 2}, "es", "con 2 o más baños"),
        ({"min_square_footage": 1076}, "pt", "a partir de 100 m²"),
        ({"max_square_footage": 1200}, "en", "up to 1,200 sq ft"),
    ],
)
def test_the_filters_in_use_are_described(filters, language, expected) -> None:
    assert describe_filters(SearchCriteria(**filters), language) == f" {expected}"


async def talk(*messages: str, language: str = "pt"):
    """Search and keep talking. Return the last reply."""
    chat = service()
    session = (await chat.start(mode="mock", language=language)).session_id
    for message in messages:
        reply = await chat.chat(session, message)
    return reply


@pytest.mark.parametrize(
    ("message", "language", "unchecked"),
    [
        ("2 quartos em Brickell com piscina, que aceite cachorro", "pt", "piscina e cachorro"),
        ("2 bedrooms in Brickell with a pool and a gym", "en", "pool and gym"),
        ("2 habitaciones en Brickell que acepten gatos", "es", "gatos"),
    ],
)
async def test_a_filter_nobody_could_check_is_never_claimed(message, language, unchecked) -> None:
    chat = service(source=QuietCatalogue())
    session = (await chat.start(mode="mock", language=language)).session_id
    found, caveat = (await chat.chat(session, message)).message.content.rsplit("? ", 1)
    assert "Brickell" in found
    assert not any(word in found for word in unchecked.split() if len(word) > 2)
    assert unchecked in caveat


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (DataSourceUnavailable("RentCast refused the API key."), "não estão disponíveis agora"),
        (UnsupportedSearch("Which state is Austin in?"), "uma cidade por vez, com o estado"),
    ],
)
async def test_a_failure_is_explained_in_the_language_of_the_customer(failure, expected) -> None:
    class Broken(LocalCatalogue):
        async def search(self, criteria):
            raise failure

    chat = service(source=Broken())
    session = (await chat.start(mode="mock", language="pt")).session_id
    content = (await chat.chat(session, "2 quartos em Brickell")).message.content
    assert expected in content
    assert str(failure) not in content


async def test_limits_that_exclude_each_other_are_asked_again() -> None:
    content = (await talk("2 quartos em Brickell, mínimo 3000 e máximo 2000")).message.content
    assert content == "O mínimo ficou maior que o máximo. Quais são os dois valores?"


async def test_yes_after_one_result_opens_it() -> None:
    found = await talk("coberturas em Miami Beach")
    assert found.total_found == 1
    reply = await talk("coberturas em Miami Beach", "sim, por favor")
    assert reply.agent_name == "Emma"
    assert reply.selected.id == found.results[0].listing.id


async def test_yes_after_several_results_asks_which() -> None:
    reply = await talk("2 quartos em Brickell", "sim")
    assert "Me diga o número, de 1 a 5" in reply.message.content


async def test_the_cheapest_is_an_order_and_cheaper_is_a_limit() -> None:
    largest = await talk("2 quartos em Brickell", "mostre os maiores")
    cheapest = await talk("2 quartos em Brickell", "mostre os maiores", "qual é o mais barato?")
    cheaper = await talk("2 quartos em Brickell", "mostre os maiores", "tem algo mais barato?")
    assert cheapest.total_found == largest.total_found
    assert cheapest.results[0].listing.price == min(c.listing.price for c in cheapest.results)
    assert 0 < cheaper.total_found < largest.total_found


async def test_no_thanks_is_not_a_search() -> None:
    assert "De nada" in (await talk("2 quartos em Brickell", "não, obrigado")).message.content
