"""Whole conversations with a known right outcome.

The tests run them against the rules. ``python -m app.evals`` runs them against the configured
models and says which one deserves to be first in the chain.
"""

from .runner import Report, new_chat, play
from .scenarios import SCENARIOS, Scenario, Step

__all__ = ["SCENARIOS", "Report", "Scenario", "Step", "new_chat", "play"]
