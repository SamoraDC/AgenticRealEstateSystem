"""Visits: free hours and the draft that fills the form."""

from datetime import date, time

from app.agents.deps import AgentDeps
from app.data import VisitProblem
from app.orchestration.state import VisitDraft


def free_hours(deps: AgentDeps, day: date) -> list[time]:
    """Return the hours still free on a day, or raise ``VisitProblem`` if the day is closed."""
    if deps.listing is None:
        raise VisitProblem("closed", "No listing is chosen.")
    if problem := deps.visits.why_closed(deps.listing, day):
        raise problem
    slots = deps.visits.slots(deps.listing, day)
    return [time.fromisoformat(slot.time) for slot in slots if slot.available]


def propose_visit(deps: AgentDeps, day: date, at: time) -> VisitDraft:
    """Check an hour and leave it ready in the form. Only the customer can send the request."""
    if deps.listing is None:
        raise VisitProblem("closed", "No listing is chosen.")
    deps.visits.check(deps.listing, day, at)
    draft = VisitDraft(property_id=deps.listing.id, day=day, at=at)
    deps.state.visit_draft = draft
    return draft
