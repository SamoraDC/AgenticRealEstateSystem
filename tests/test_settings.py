"""The example of the .env file is the manual most people read, so it must match the settings."""

import re
from pathlib import Path

from config import Settings
from config.settings import PROJECT_ROOT
from tests.support import settings

EXAMPLE = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
LINES = dict(re.findall(r"^(?:# )?([A-Z][A-Z_]+)=(.*)$", EXAMPLE, re.MULTILINE))
SAMPLES = {"OLLAMA_BASE_URL", "LLM_CHAIN"}  # off by default, so the example shows how to use them


def test_the_example_mentions_every_setting_and_nothing_else() -> None:
    assert {name.lower() for name in LINES} == set(Settings.model_fields)


def test_the_example_shows_the_default_values(monkeypatch) -> None:
    defaults = settings()
    for name in LINES.keys() - SAMPLES:
        monkeypatch.setenv(name, LINES[name])
    assert settings() == defaults


def test_values_of_a_template_are_not_keys() -> None:
    config = settings(groq_api_key="your_groq_api_key", google_api_key="  ")
    assert config.groq_api_key is None
    assert config.google_api_key is None


def test_a_relative_path_starts_at_the_project() -> None:
    assert settings(database_path="data/other.db").database_path == PROJECT_ROOT / "data/other.db"
    absolute = Path("/tmp/other.db").absolute()
    assert settings(database_path=absolute).database_path == absolute
