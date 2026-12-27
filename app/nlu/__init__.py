"""Deterministic reading of customer messages in Portuguese, English and Spanish.

It costs no model call. The router uses it for requests that leave no doubt, and the offline
model uses it to keep the chat useful when no provider is available.
"""

from .dates import parse_date, parse_period, parse_time
from .intents import Intent, read_intent, result_reference
from .language import LANGUAGES, Language, detect_language, follow_language, plain
from .search_terms import fully_read, only_filters, parse_search

__all__ = [
    "LANGUAGES",
    "Intent",
    "Language",
    "detect_language",
    "follow_language",
    "fully_read",
    "only_filters",
    "parse_date",
    "parse_period",
    "parse_search",
    "parse_time",
    "plain",
    "read_intent",
    "result_reference",
]
