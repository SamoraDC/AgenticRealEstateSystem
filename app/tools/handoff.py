"""Passing the customer from one agent to another."""

from dataclasses import dataclass

from app.agents.deps import AgentDeps
from app.orchestration.state import DISPLAY_NAMES, AgentName


@dataclass(frozen=True)
class Handoff:
    """A decision to let a colleague answer the pending message.

    It carries no facts. The colleague receives the customer's own words and the shared state.
    """

    source: AgentName
    target: AgentName
    reason: str


class CannotHandOver(Exception):
    """The transfer makes no sense now. The message says what to do instead."""


def resolve_listing(deps: AgentDeps, result_number: int | None) -> str | None:
    """Return the listing meant by a number, by the current choice or by a single result."""
    state = deps.state
    if result_number is not None:
        found = state.result_id(result_number)
        if found is None:
            shown = len(state.result_ids)
            raise CannotHandOver(
                f"There is no result {result_number}. "
                + (f"The results go from 1 to {shown}." if shown else "No results were shown yet.")
            )
        return found
    if state.selected_id:
        return state.selected_id
    return state.result_ids[0] if len(state.result_ids) == 1 else None


def hand_over(
    deps: AgentDeps, target: AgentName, reason: str, result_number: int | None = None
) -> Handoff:
    """Choose the listing, if the colleague needs one, and allow the transfer or explain why not."""
    if target in deps.already_ran or deps.handoffs_left <= 0:
        raise CannotHandOver(
            f"{DISPLAY_NAMES[target]} cannot take this message. Answer it yourself with what you "
            "know, or ask the customer one question."
        )
    if target != "search_agent":
        listing = resolve_listing(deps, result_number)
        if listing is None and deps.state.result_ids:
            raise CannotHandOver(
                "No listing is chosen. Ask the customer which result they mean, "
                f"from 1 to {len(deps.state.result_ids)}."
            )
        if listing is None:
            raise CannotHandOver("No listing is chosen. Help the customer to find one first.")
        deps.state.select(listing)
    return Handoff(deps.agent, target, reason.strip()[:200])
