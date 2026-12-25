"""Settings read from environment variables and from the ``.env`` file.

No secret has a default value here. A missing key turns the matching provider off and the
application says so, instead of pretending that it works.
"""

import re
from datetime import time
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    AliasChoices,
    BeforeValidator,
    Field,
    SecretStr,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DataMode = Literal["mock", "real"]

_PLACEHOLDER = re.compile(r"^(sk-or-v1-)?(your|<|xxx|changeme)", re.IGNORECASE)


def _drop_placeholder(value: Any) -> Any:
    """Treat template values such as ``your_groq_api_key`` as "not configured"."""
    if isinstance(value, str):
        value = value.strip()
        if not value or _PLACEHOLDER.match(value):
            return None
    return value


def _split_commas(value: Any) -> Any:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


Secret = Annotated[SecretStr | None, BeforeValidator(_drop_placeholder)]
OptionalText = Annotated[str | None, BeforeValidator(_drop_placeholder)]
CommaSeparated = Annotated[list[str], NoDecode, BeforeValidator(_split_commas)]
# A relative path starts at the project, whatever folder the command runs in
ProjectPath = Annotated[Path, AfterValidator(lambda path: PROJECT_ROOT / path)]


class Settings(BaseSettings):
    """Everything that can be configured without touching the code."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        populate_by_name=True,
    )

    # Application
    app_name: str = "Agentic Real Estate"
    environment: str = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        "INFO", validation_alias=AliasChoices("LOG_LEVEL", "OBS_LOG_LEVEL")
    )
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: CommaSeparated = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8000",
    ]
    dashboard_enabled: bool = True
    database_path: ProjectPath = PROJECT_ROOT / "data" / "app.db"
    session_ttl_hours: int = Field(72, ge=1)
    chat_messages_per_minute: int = Field(20, ge=1)

    # Listings: "mock" is the local catalogue, "real" is RentCast
    data_mode: DataMode = "mock"
    rentcast_api_key: Secret = None
    rentcast_base_url: str = "https://api.rentcast.io/v1"
    rentcast_monthly_limit: int = Field(50, ge=0)
    rentcast_cache_hours: int = Field(24, ge=1)
    rentcast_default_city: str = "Miami"
    rentcast_default_state: str = "FL"

    # Language models. Every provider below has a free tier; configure as many as you want.
    groq_api_key: Secret = None
    google_api_key: Secret = Field(
        None, validation_alias=AliasChoices("GOOGLE_API_KEY", "GEMINI_API_KEY")
    )
    openrouter_api_key: Secret = None
    cloudflare_api_token: Secret = None
    cloudflare_account_id: OptionalText = None
    nvidia_api_key: Secret = None
    ollama_base_url: OptionalText = None
    ollama_model: str = "gemma4:e2b"
    llm_chain: CommaSeparated = []
    llm_temperature: float = Field(0.2, ge=0, le=2)
    llm_max_tokens: int = Field(1024, ge=256)
    llm_timeout_seconds: float = Field(15, gt=0)
    turn_timeout_seconds: float = Field(45, gt=0)
    max_handoffs_per_turn: int = Field(2, ge=0)
    history_messages: int = Field(12, ge=2)

    # Visits
    visit_opens: time = time(9)
    visit_closes: time = time(18)
    visit_on_saturdays: bool = False
    visit_slot_minutes: int = Field(60, ge=15, le=240)
    visit_min_notice_hours: int = Field(2, ge=0)
    visit_max_days_ahead: int = Field(60, ge=1)

    # Observability
    logfire_token: Secret = None
    logfire_include_content: bool = False

    @model_validator(mode="after")
    def _check_visit_hours(self) -> "Settings":
        if self.visit_opens >= self.visit_closes:
            raise ValueError("VISIT_OPENS must be earlier than VISIT_CLOSES")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the settings of this process, read once."""
    return Settings()
