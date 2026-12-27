"""What the code corrects in a model: a filter it misread, an hour nobody chose, an amount."""

import pytest

from tests.support import BRICKELL, Script, call, say, service


async def test_the_filters_that_the_model_forgot_are_added() -> None:
    wishes = ["2 quartos", "calmo, com piscina"]
    search = call("search_properties", city="Brickell", state="FL", wishes=wishes)
    script = Script(search, "Encontrei duas opções. A primeira é a mais barata.")
    chat = service(script)
    reply = await say(chat, "Oi, procuro um apartamento de 2 quartos em Brickell até 6 mil dólares")
    state = chat.load(reply.session_id)
    assert (state.criteria.min_bedrooms, state.criteria.max_bedrooms) == (2, 2)
    assert (state.criteria.max_price, state.criteria.property_type) == (6000, "Apartment")
    assert state.wishes == ["calmo, com piscina"], "2 bedrooms is a filter now"
    fixed = "Corrected by the message: type Apartment or Condo; rent up to $6,000; bedrooms 2."
    assert fixed in script.read()
    assert chat.traces.latest(1)[0]["guardrails"] == ["filters"]


@pytest.mark.parametrize(
    ("message", "sent", "expected"),
    [
        (
            "quero 3 quartos em Brickell até 1500 dólares",
            {"city": "Brickell", "min_price": 1500, "min_bedrooms": 3},
            {"max_price": 1500, "min_bedrooms": 3, "max_bedrooms": 3},
        ),
        (
            "apartamentos em Brickell",
            {"city": "Miami", "state": "FL", "property_type": "Condo"},
            {},
        ),
        (
            "Brickell com piscina",
            {"city": "Brickell", "wishes": ["piscina"]},
            {"amenities": ["pool"]},
        ),
    ],
)
async def test_a_wrong_reading_of_a_clear_message_is_corrected(message, sent, expected) -> None:
    chat = service(Script(call("search_properties", **sent), "Veja o que encontrei."))
    reply = await say(chat, message)
    found = chat.load(reply.session_id).criteria.active()
    assert found.pop("city") == "Brickell"
    assert found.pop("property_type", "Apartment") == "Apartment"
    assert found == expected


async def test_a_filter_written_as_a_wish_is_a_filter() -> None:
    message = "na verdade, tem algo mais silencioso com 2 quartos em Wynwood?"
    wishes = ["Wynwood", "2 quartos", "pool", "silencioso"]
    script = Script(call("search_properties", city="Miami", wishes=wishes), "Encontrei opções.")
    chat = service(script)
    reply = await say(chat, message)
    state = chat.load(reply.session_id)
    assert (state.criteria.city, state.criteria.max_bedrooms) == ("Wynwood", 2)
    assert state.criteria.amenities == [], "a pool may be just a preference"
    assert state.wishes == ["pool", "silencioso"]


@pytest.mark.parametrize(
    ("message", "sent", "used"),
    [
        ("tem outro mais barato em Wynwood?", "Miami", "Wynwood"),
        ("moro em Wynwood e aceito qualquer lugar de Miami", "Miami", "Miami"),
        ("não gostei de Wynwood, o que mais tem?", "Miami", "Miami"),
        ("algo perto do trabalho, em Wynwood", "Brickell", "Brickell"),
    ],
)
async def test_the_place_is_the_one_that_the_customer_named(message, sent, used) -> None:
    chat = service(Script(call("search_properties", city=sent), "Encontrei opções."))
    reply = await say(chat, message)
    assert chat.load(reply.session_id).criteria.city == used


async def test_a_new_filter_is_saved_even_if_the_homes_on_screen_fit() -> None:
    script = Script(
        call("search_properties", city="Wynwood", property_type="Studio"),
        "Two studios match.",
        "Both studios fit your budget.",
        call("search_properties", max_price=2000),
        "Both studios fit your budget.",
    )
    chat = service(script)
    reply = await say(chat, "studios in Wynwood", "my budget is $2,000", language="en")
    assert (
        "The customer has just given filters that are not in use: rent up to $2,000"
        in script.read()
    )
    assert chat.load(reply.session_id).criteria.max_price == 2000
    assert reply.answered_by == "model"
    assert chat.traces.latest(1)[0]["guardrails"] == ["filters"]


async def test_a_question_about_the_results_is_not_a_filter() -> None:
    script = Script(BRICKELL, "Encontrei 3 opções em Brickell.", "As três têm piscina.")
    reply = await say(service(script), "2 quartos em Brickell até 6 mil", "tem piscina?")
    assert reply.message.content == "As três têm piscina."
    assert reply.results == []


async def test_an_empty_search_says_how_far_the_budget_is() -> None:
    search = call("search_properties", city="Brickell", min_bedrooms=3, max_price=1500)
    script = Script(search, "Nada até US$ 1.500. O mais próximo custa US$ 4.700.")
    message = "quero 3 quartos em Brickell até 1500 dólares"
    await say(service(script), message)
    assert "Listings found by dropping one filter: price: 7." in script.read()
    assert "The rent closest to the limit is $4,700." in script.read()

    reply = await say(service(), message)
    assert "Sem o limite de preço encontro 7" in reply.message.content
    assert "O aluguel mais próximo do limite é de US$ 4.700." in reply.message.content


async def test_a_filter_already_in_use_is_not_added_again() -> None:
    script = Script(
        BRICKELL,
        "Encontrei opções em Brickell.",
        call("search_properties", amenities=["gym"]),
        "Com academia sobram estas.",
        call("search_properties"),
        "Com piscina também sobram estas.",
    )
    chat = service(script)
    reply = await say(chat, "2 quartos em Brickell até 6 mil", "em Brickell com academia")
    assert "Corrected by the message" not in script.read()
    reply = await chat.chat(reply.session_id, "com piscina")
    assert chat.load(reply.session_id).criteria.amenities == ["gym", "pool"]
    assert "Corrected by the message: must have gym, pool" in script.read()


@pytest.mark.parametrize(
    ("message", "sent"),
    [
        ("Brickell até 5 mil, mas posso ir até 6 mil", {"city": "Brickell", "max_price": 6000}),
        ("esquece o limite de 5 mil em Brickell", {"city": "Brickell", "remove": ["price"]}),
        ("piscina seria bom, em Brickell", {"city": "Brickell", "wishes": ["pool if possible"]}),
        ("hoje vivo num 3 quartos em Doral, quero Brickell", {"city": "Brickell"}),
        ("ganho 8 mil e trabalho no Doral, quero Brickell", {"city": "Brickell"}),
    ],
)
async def test_the_model_decides_what_the_customer_meant(message: str, sent: dict) -> None:
    chat = service(Script(call("search_properties", **sent), "Aqui estão algumas opções."))
    reply = await say(chat, message)
    found = chat.load(reply.session_id).criteria
    assert found.city == "Brickell"
    assert found.max_price == sent.get("max_price")
    assert (found.amenities, found.min_bedrooms) == ([], None)


async def test_an_impossible_hour_goes_back_to_the_model() -> None:
    script = Script(
        call("prepare_visit", day="2026-12-27", hour="10:00"),
        "Aos domingos não há visitas. Pode ser na segunda às 10h?",
    )
    chat = service(script)
    reply = await say(chat, "domingo às 10h", agent="scheduling_agent", property_id="prop_010")
    assert "There are no visits on Sundays" in script.read()
    assert reply.visit_draft is None


async def test_a_refused_day_is_not_suggested_to_the_model() -> None:
    script = Script(call("prepare_visit", day="2026-12-30", hour="14:00"))
    message = "terça não dá, pode ser quarta às 14h?"
    await say(service(script), message, agent="scheduling_agent", property_id="prop_010")
    assert "read from the message: 2026-12-30 (Wednesday) 14:00" in script.prompt()


async def test_a_day_and_an_hour_are_not_asked_twice() -> None:
    script = Script(
        "Qual dia e horário ficam melhores para você?",
        call("prepare_visit", day="2026-12-29", hour="14:00"),
    )
    chat = service(script)
    reply = await say(chat, "terça às 14h", agent="scheduling_agent", property_id="prop_010")
    assert "2026-12-29 at 14:00, which is free" in script.read()
    assert str(reply.visit_draft.day) == "2026-12-29"
    assert chat.traces.latest(1)[0]["guardrails"] == ["visit"]


@pytest.mark.parametrize(
    "offer",
    [
        "Tenho segunda, 28/12, às 10:00, ou terça, 29/12, às 14:00. Qual você prefere?",
        "Tenho 2026-12-28 às 10:00 ou 2026-12-29 às 14:00. Qual você prefere?",
    ],
)
async def test_only_the_customer_chooses_the_hour(offer: str) -> None:
    chosen = call("prepare_visit", day="2026-12-28", hour="10:00")
    script = Script(chosen, offer, chosen)
    chat = service(script)
    start = {"agent": "property_agent", "property_id": "prop_010"}
    reply = await say(chat, "quero agendar uma visita", **start)
    assert (reply.agent_name, reply.visit_draft) == ("Mike", None)
    assert "The customer did not say the day and the hour" in script.read()
    assert "If they left it to you, call it again" in script.read()
    assert chat.traces.latest(1)[0]["guardrails"] == ["visit"]

    reply = await chat.chat(reply.session_id, "a primeira")
    assert f"{reply.visit_draft.day} {reply.visit_draft.at:%H:%M}" == "2026-12-28 10:00"
    assert len(script.requests) == 3


async def test_there_are_no_hours_to_offer_without_a_listing() -> None:
    script = Script(
        BRICKELL,
        "Encontrei 3 opções em Brickell.",
        call("check_day", day="2026-12-26"),
        "Posso agendar para amanhã, 26/12, às 10:00 ou às 14:00. Qual horário prefere?",
        "Qual das três opções você quer visitar?",
    )
    chat = service(script)
    reply = await say(chat, "2 quartos em Brickell até 6 mil", "quero agendar uma visita")
    assert "Chosen listing: none yet, so there are no hours to offer" in script.prompt(2)
    assert "Ask which result they want to visit" in script.read()
    assert reply.message.content == "Qual das três opções você quer visitar?"
    assert chat.traces.latest(1)[0]["guardrails"] == ["visit"]


async def test_an_offer_is_still_valid_after_a_question() -> None:
    script = Script(
        "Tenho segunda, 28/12, às 10:00, ou terça, 29/12, às 14:00. Qual você prefere?",
        "Aceita animais pequenos.",
        call("transfer_to_scheduling_agent", reason="visit"),
        call("prepare_visit", day="2026-12-28", hour="10:00"),
    )
    chat = service(script)
    messages = ("quais horários tem?", "aceita cachorro?", "então quero a primeira")
    start = {"agent": "scheduling_agent", "property_id": "prop_010"}
    reply = await say(chat, *messages, **start)
    assert str(reply.visit_draft.day) == "2026-12-28"
    assert len(script.requests) == 4


async def test_the_day_and_the_hour_may_come_in_two_messages() -> None:
    script = Script(
        "Que horas ficam boas para você?", call("prepare_visit", day="2026-12-29", hour="14:00")
    )
    start = {"agent": "scheduling_agent", "property_id": "prop_010"}
    reply = await say(service(script), "pode ser na terça", "às duas da tarde", **start)
    assert (str(reply.visit_draft.day), len(script.requests)) == ("2026-12-29", 2)


async def test_a_miscounted_weekday_is_corrected() -> None:
    script = Script(
        call("prepare_visit", day="2026-12-30", hour="14:00"),
        call("prepare_visit", day="2026-12-29", hour="14:00"),
    )
    start = {"agent": "scheduling_agent", "property_id": "prop_010"}
    reply = await say(service(script), "terça às 14h", **start)
    assert "The message seems to ask for Tuesday, 2026-12-29" in script.read()
    assert str(reply.visit_draft.day) == "2026-12-29"


async def test_a_model_that_is_sure_of_the_hour_is_heard() -> None:
    late = call("prepare_visit", day="2026-12-29", hour="17:00")
    script = Script(late, late)
    start = {"agent": "scheduling_agent", "property_id": "prop_010"}
    reply = await say(service(script), "terça, no último horário", **start)
    assert f"{reply.visit_draft.at:%H:%M}" == "17:00"


async def test_a_model_that_keeps_asking_does_not_hold_the_visit() -> None:
    chat = service(Script("Qual dia você prefere?", "E qual horário?"))
    reply = await say(chat, "terça às 14h", agent="scheduling_agent", property_id="prop_010")
    assert reply.answered_by == "rules"
    assert (str(reply.visit_draft.day), f"{reply.visit_draft.at:%H:%M}") == ("2026-12-29", "14:00")


async def test_an_invented_amount_is_corrected_before_it_is_sent() -> None:
    script = Script("O condomínio custa US$ 450 por mês.", "O anúncio não informa o condomínio.")
    chat = service(script)
    reply = await say(
        chat, "quanto é o condomínio?", agent="property_agent", property_id="prop_010"
    )
    assert reply.message.content == "O anúncio não informa o condomínio."
    assert chat.traces.latest(1)[0]["guardrails"] == ["amount"]


async def test_a_model_that_insists_is_replaced_by_the_rules() -> None:
    script = Script("O condomínio custa US$ 450 por mês.", "São US$ 450 mesmo, por mês.")
    chat = service(script)
    reply = await say(
        chat, "quanto é o condomínio?", agent="property_agent", property_id="prop_010"
    )
    assert reply.answered_by == "rules"
    assert "450" not in reply.message.content
    assert "O anúncio não informa" in reply.message.content
