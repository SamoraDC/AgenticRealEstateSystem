"""Logs in the terminal and, with a token, traces in Logfire."""

import logging

from config import Settings


def setup_observability(settings: Settings) -> None:
    """Configure the logs of the process. Messages stay in ASCII for old Windows consoles."""
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if settings.logfire_token is None:
        return

    import logfire

    logfire.configure(
        token=settings.logfire_token.get_secret_value(),
        service_name="agentic-real-estate",
        environment=settings.environment,
        console=False,
    )
    # What customers write leaves this machine only if LOGFIRE_INCLUDE_CONTENT says so.
    logfire.instrument_pydantic_ai(include_content=settings.logfire_include_content)
