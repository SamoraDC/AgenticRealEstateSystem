"""Health, dashboard, static files and errors."""

import logging
import socket

import pytest

from app.api import create_app
from app.api.limits import RateLimiter
from config import PROJECT_ROOT
from tests.api.conftest import make_client
from tests.support import settings


async def test_health_says_what_can_be_used(client) -> None:
    health = (await client.get("/api/health")).json()["data"]
    assert health["status"] == "ok"
    assert health["modes"]["mock"]["available"] is True
    assert "Brickell" in health["modes"]["mock"]["areas"]
    assert health["modes"]["real"] == {"available": False, "areas": [], "usage": None}
    assert health["nextModel"] == "offline"
    assert health["dashboard"] is True  # the interface shows the link only when it works


async def test_dashboard_shows_the_turns_without_the_words(client) -> None:
    started = await client.post("/api/agent/session/start", json={"language": "pt"})
    session = started.json()["data"]["sessionId"]
    message = "studios em Wynwood para a familia do segredo-123, ana@example.com"
    await client.post("/api/agent/chat", json={"sessionId": session, "message": message})

    response = await client.get("/api/dashboard")
    data = response.json()["data"]
    assert data["totals"]["turns"] == 1
    assert data["conversations"] == 1
    assert data["turns"][0]["tool_calls"][0]["name"] == "search_properties"
    for secret in ("segredo-123", "ana@example.com", session):
        assert secret not in response.text
    assert "Agents dashboard" in (await client.get("/dashboard")).text


async def test_the_dashboard_can_be_turned_off() -> None:
    async with make_client(dashboard_enabled=False) as client:
        assert (await client.get("/api/dashboard")).status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/..%2f.env",
        "/%2e%2e/.env",
        "/..%2f..%2fconfig%2fsettings.py",
        "/..%2f..%2f..%2f..%2f..%2f..%2fetc%2fhostname",
        "/assets/..%2f..%2f..%2fREADME.md",
        "//etc/hostname",
    ],
)
async def test_only_the_built_frontend_can_be_read(client, path: str) -> None:
    for accept in ("*/*", "text/html"):
        response = await client.get(path, headers={"accept": accept})
        if response.status_code == 200:  # the page of the application, for the browser router
            assert response.content == (PROJECT_ROOT / "frontend/dist/index.html").read_bytes()
        else:
            assert response.status_code == 404
        assert socket.gethostname() not in response.text


async def test_the_browser_can_open_any_page_of_the_interface(client) -> None:
    page = await client.get("/visits", headers={"accept": "text/html"})
    assert page.status_code == 200
    assert '<div id="root">' in page.text


async def test_failures_do_not_leak_internals(client, monkeypatch, caplog) -> None:
    def broken(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr("app.orchestration.service.ChatService.load", broken)
    with caplog.at_level(logging.ERROR):
        response = await client.get("/api/agent/session/x/history")
    assert response.status_code == 500
    assert response.json()["code"] == "internal"
    assert "secret detail" not in response.text
    assert "secret detail" in caplog.text


async def test_other_sites_cannot_call_the_api(client) -> None:
    good = await client.get("/api/health", headers={"origin": "http://localhost:3000"})
    assert good.headers["access-control-allow-origin"] == "http://localhost:3000"
    bad = await client.get("/api/health", headers={"origin": "https://example.com"})
    assert "access-control-allow-origin" not in bad.headers


async def test_opens_and_closes_by_itself(tmp_path) -> None:
    config = settings(database_path=tmp_path / "app.db", rentcast_api_key="k", groq_api_key="k")
    app = create_app(config)
    async with app.router.lifespan_context(app):
        assert set(app.state.services.sources) == {"mock", "real"}
        assert app.state.services.chat.chain.configured[0] == "groq:openai/gpt-oss-120b"
    assert (tmp_path / "app.db").exists()


def test_the_limit_is_per_client_and_per_minute() -> None:
    now = [0.0]
    limiter = RateLimiter(2, clock=lambda: now[0])
    assert limiter.wait("a") == limiter.wait("a") == 0
    now[0] = 20
    assert limiter.wait("a") == 40
    assert limiter.wait("b") == 0
    now[0] = 60
    assert limiter.wait("a") == 0
