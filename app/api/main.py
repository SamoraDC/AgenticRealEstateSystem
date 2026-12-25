"""Puts the application together."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.observability import setup_observability
from app.services import Services, open_services
from config import PROJECT_ROOT, Settings, get_settings

from .errors import install_error_handlers
from .limits import RateLimiter
from .routes import agent, appointments, dashboard, properties, system

logger = logging.getLogger(__name__)

FRONTEND = PROJECT_ROOT / "frontend" / "dist"


def _report(services: Services) -> None:
    models = services.chat.chain.configured
    logger.info("Listings: %s", ", ".join(services.sources))
    if models:
        logger.info("Models, in order: %s", ", ".join(models))
    else:
        logger.warning("No model has a key. Answers will be written by rules. See .env.example")


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    """Return the application. Tests bring their own services."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if services is not None:
            app.state.services = services
            yield
            return
        setup_observability(settings)
        async with open_services(settings) as opened:
            app.state.services = opened
            _report(opened)
            yield

    app = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.limiter = RateLimiter(settings.chat_messages_per_minute)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )
    install_error_handlers(app)
    for part in (system, properties, appointments, agent):
        app.include_router(part.router)
    if settings.dashboard_enabled:
        app.include_router(dashboard.router)
    if (FRONTEND / "index.html").is_file():
        app.frontend("/", directory=FRONTEND, fallback="index.html")
    return app
