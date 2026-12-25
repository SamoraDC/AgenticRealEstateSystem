"""Conversations over HTTP, answered by the rules."""

from tests.api.conftest import make_client


async def start(client, **values):
    response = await client.post("/api/agent/session/start", json=values)
    assert response.status_code == 200, response.text
    return response.json()["data"]


async def test_a_conversation_from_search_to_visit(client) -> None:
    reply = await start(client, language="pt")
    session = {"sessionId": reply["sessionId"]}
    assert reply["agentName"] == "Alex"
    assert reply["suggestions"]

    message = {"message": "apartamentos de 2 quartos em Brickell"}
    reply = (await client.post("/api/agent/chat", json=session | message)).json()["data"]
    assert reply["results"][0]["number"] == 1
    listing = reply["results"][0]["listing"]
    assert listing["city"] == "Brickell"

    click = {"message": "Quero visitar", "action": {"type": "visit", "propertyId": listing["id"]}}
    reply = (await client.post("/api/agent/chat", json=session | click)).json()["data"]
    assert reply["agentName"] == "Mike"

    message = {"message": "terça às 14h"}
    reply = (await client.post("/api/agent/chat", json=session | message)).json()["data"]
    draft = reply["visitDraft"]
    assert draft == {"propertyId": listing["id"], "day": "2026-12-29", "at": "14:00:00"}

    history = await client.get(f"/api/agent/session/{session['sessionId']}/history")
    lines = history.json()["data"]["messages"]
    assert [line["role"] for line in lines] == ["assistant", *["user", "assistant"] * 3]
    assert {line["agent"] for line in lines if line["role"] == "assistant"} == {
        "search_agent",
        "scheduling_agent",
    }

    assert (await client.post("/api/agent/session/end", json=session)).status_code == 200
    gone = await client.post("/api/agent/chat", json=session | message)
    assert (gone.status_code, gone.json()["code"]) == (404, "session_not_found")


async def test_a_conversation_about_a_listing(client) -> None:
    reply = await start(client, propertyId="prop_010", agentMode="details", language="es")
    assert reply["agentName"] == "Emma"
    assert reply["selected"]["id"] == "prop_010"
    reply = await start(client, propertyId="prop_010", agentMode="schedule")
    assert reply["agentName"] == "Mike"


async def test_refuses_wrong_requests(client) -> None:
    missing = await client.post("/api/agent/session/start", json={"propertyId": "nope"})
    assert missing.status_code == 404
    live = await client.post("/api/agent/session/start?mode=real", json={})
    assert live.status_code == 503
    session = {"sessionId": (await start(client))["sessionId"]}
    for message in ("", "   ", "a" * 2001):
        response = await client.post("/api/agent/chat", json=session | {"message": message})
        assert response.status_code == 422


async def test_one_client_cannot_spend_the_quota_of_everyone() -> None:
    async with make_client(chat_messages_per_minute=3) as client:
        session = {"sessionId": (await start(client))["sessionId"], "message": "oi"}
        for _ in range(2):
            assert (await client.post("/api/agent/chat", json=session)).status_code == 200
        refused = await client.post("/api/agent/chat", json=session)
        assert refused.status_code == 429
        assert refused.json()["code"] == "too_many_requests"
        assert 1 <= int(refused.headers["retry-after"]) <= 60
        assert (await client.get("/api/health")).status_code == 200


async def test_the_agents_know_that_the_form_was_sent(client) -> None:
    reply = await start(client, propertyId="prop_010", agentMode="schedule", language="pt")
    session = {"sessionId": reply["sessionId"]}
    body = session | {"message": "terça às 14h"}
    assert (await client.post("/api/agent/chat", json=body)).json()["data"]["visitDraft"]

    form = session | {
        "propertyId": "prop_010",
        "clientName": "Ana Souza",
        "clientEmail": "ana@example.com",
        "clientPhone": "+1 305 555 0100",
        "preferredDate": "2026-12-29",
        "preferredTime": "14:00",
    }
    visit = (await client.post("/api/appointments", json=form)).json()["data"]
    history = await client.get(f"/api/agent/session/{session['sessionId']}/history")
    last = history.json()["data"]["messages"][-1]
    assert "pedido foi enviado" in last["content"]
    assert "ana@example.com" not in history.text

    body = session | {"message": "quando é minha visita?"}
    reply = (await client.post("/api/agent/chat", json=body)).json()["data"]
    assert reply["visitDraft"] is None
    assert "29 de dezembro, às 14:00" in reply["message"]["content"]

    # Cancelled on another page, without a word to the agents
    assert (await client.delete(f"/api/appointments/{visit['id']}")).status_code == 200
    reply = (await client.post("/api/agent/chat", json=body)).json()["data"]
    assert "aguarda" not in reply["message"]["content"]


async def test_a_reload_finds_the_conversation_as_it_was(client) -> None:
    reply = await start(client, language="pt")
    session = {"sessionId": reply["sessionId"]}
    path = f"/api/agent/session/{session['sessionId']}/history"

    body = session | {"message": "2 quartos em Brickell"}
    found = (await client.post("/api/agent/chat", json=body)).json()["data"]
    current = (await client.get(path)).json()["data"]["current"]
    assert found["results"] and current["results"] == found["results"]
    assert current["suggestions"] == found["suggestions"]

    body = session | {"message": "quero visitar a opção 2 na terça às 14h"}
    visit = (await client.post("/api/agent/chat", json=body)).json()["data"]
    current = (await client.get(path)).json()["data"]["current"]
    assert visit["visitDraft"] and current["visitDraft"] == visit["visitDraft"]
    assert current["agentName"] == "Mike"


async def test_a_visit_is_saved_even_if_the_conversation_expired(client) -> None:
    form = {
        "propertyId": "prop_010",
        "clientName": "Ana Souza",
        "clientEmail": "ana@example.com",
        "clientPhone": "+1 305 555 0100",
        "preferredDate": "2026-12-29",
        "preferredTime": "15:00",
        "sessionId": "gone",
    }
    assert (await client.post("/api/appointments", json=form)).status_code == 201
