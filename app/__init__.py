"""Agentic Real Estate: rental search, property questions and visit scheduling."""

import os

# PydanticAI prints a banner and checks PyPI for updates once a day. A server should do neither.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

__version__ = "2.0.0"
