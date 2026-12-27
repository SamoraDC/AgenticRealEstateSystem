"""The only code that changes the shared state. Models ask for an action, these functions do it.

The agents and the offline replies use the same functions, so both obey the same rules.
"""

from .handoff import CannotHandOver, Handoff, hand_over, resolve_listing
from .search import FilterName, SearchReport, SearchRequest, correct, run_search
from .visits import doubt, free_hours, propose_visit, read_when

__all__ = [
    "CannotHandOver",
    "FilterName",
    "Handoff",
    "SearchReport",
    "SearchRequest",
    "correct",
    "doubt",
    "free_hours",
    "hand_over",
    "propose_visit",
    "read_when",
    "resolve_listing",
    "run_search",
]
