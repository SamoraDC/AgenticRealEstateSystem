"""Deterministic reading of what customers write.

It costs no model call. The router uses it for requests that leave no doubt, and the offline
model uses it to keep the chat useful when no provider is available.
"""

from .dates import parse_date, parse_offer, parse_period, parse_time
from .intents import Intent, read_intent, result_reference
from .search_terms import fully_read, only_filters, parse_search
from .words import in_english, plain

__all__ = [
    "Intent",
    "fully_read",
    "in_english",
    "only_filters",
    "parse_date",
    "parse_offer",
    "parse_period",
    "parse_search",
    "parse_time",
    "plain",
    "read_intent",
    "result_reference",
]
