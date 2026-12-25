"""An application with everything in memory and a fixed date."""

from collections.abc import AsyncIterator

import httpx
import pytest

from app.api import create_app
from app.services import Services
from tests.support import service, settings


def make_client(**values) -> httpx.AsyncClient:
    config = settings(**values)
    chat = service(**values)
    app = create_app(config, Services(config, dict(chat.sources), chat.visits, chat))
    app.state.services = Services(config, dict(chat.sources), chat.visits, chat)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with make_client(chat_messages_per_minute=1000) as opened:
        yield opened
