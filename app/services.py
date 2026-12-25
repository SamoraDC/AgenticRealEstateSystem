"""Builds the parts of the application once and closes them in order."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from app.data import Database, LocalCatalogue, PropertySource, RentCastSource, VisitBook
from app.llm import ModelChain
from app.orchestration.service import ChatService
from config import Settings
from config.settings import DataMode


@dataclass(frozen=True)
class Services:
    """What the API, the terminal chat and the dashboard share."""

    settings: Settings
    sources: dict[DataMode, PropertySource]
    visits: VisitBook
    chat: ChatService


@asynccontextmanager
async def open_services(settings: Settings) -> AsyncIterator[Services]:
    """Open the database and the HTTP clients, and close them at the end."""
    database = Database(settings.database_path)
    sources: dict[DataMode, PropertySource] = {"mock": LocalCatalogue()}
    rentcast = RentCastSource(settings, database) if settings.rentcast_api_key else None
    if rentcast:
        sources["real"] = rentcast
    visits = VisitBook(settings, database)
    chain = ModelChain(settings)
    await chain.open()
    try:
        chat = ChatService(settings, database, sources, visits, chain)
        yield Services(settings, sources, visits, chat)
    finally:
        await chain.close()
        if rentcast:
            await rentcast.close()
        database.close()
