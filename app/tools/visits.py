"""Visits: free hours and the draft that fills the form."""

import re
from datetime import date, time

from app.agents.deps import AgentDeps
from app.data import VisitProblem
from app.nlu import parse_date, parse_offer, parse_period, parse_time
from app.orchestration.state import VisitDraft
from app.texts.formats import clock


def read_when(deps: AgentDeps, message: str | None = None) -> tuple[date | None, time | None]:
    """Read the day and the hour in a message. Models miscount weekdays, the rules do not."""
    text = deps.message if message is None else message
    today = deps.visits.now(deps.listing).date() if deps.listing else deps.visits.local_now().date()
    day, at = parse_date(text, today), parse_time(text)
    last = deps.state.dialogue[-1] if deps.state.dialogue else None
    if message is None and last and last.agent == "scheduling_agent":
        return _complete(day, at, parse_offer(last.content, today), parse_period(text))
    return day, at


def _complete(
    day: date | None,
    at: time | None,
    offer: list[tuple[date, time]],
    period: tuple[time, time] | None,
) -> tuple[date | None, time | None]:
    """Find in the last offer what "10am works" or "Tuesday is fine" leaves out, if it is clear."""
    if at and not day:
        days = {when for when, hour in offer if hour == at} or {when for when, _ in offer}
        day = days.pop() if len(days) == 1 else None
    elif day and not at:
        low, high = period or (time.min, time.max)
        hours = {hour for when, hour in offer if when == day and low <= hour < high}
        at = hours.pop() if len(hours) == 1 else None
    return day, at


def doubt(deps: AgentDeps, day: date, at: time) -> str | None:
    """Say why a day or an hour does not look like a choice of the customer, or return None."""
    wanted, hour = read_when(deps)
    if wanted and wanted != day:
        return f"The message seems to ask for {wanted:%A}, {wanted}."
    if hour and hour != at:
        return f"The message seems to ask for {clock(hour)}."
    recent, draft = deps.state.dialogue[-4:], deps.state.visit_draft
    said = [read_when(deps, line.content) for line in recent if line.role == "user"]
    offer = " ".join(line.content for line in recent if line.agent == "scheduling_agent")
    days = {int(number) for number in re.findall(r"(?<!\d)\d{1,2}(?!\d)", offer)}
    hours = {int(number) for number in re.findall(r"(?<![\d/])\d{1,2}(?![\d/])", offer)}
    missing = []
    if not (
        wanted
        or (draft and draft.day == day)
        or day.day in days
        or any(earlier == day for earlier, _ in said)
    ):
        missing.append("the day")
    if not (
        hour
        or (draft and draft.at == at)
        or hours & {at.hour, at.hour % 12 or 12}
        or any(earlier == at for _, earlier in said)
    ):
        missing.append("the hour")
    if not missing:
        return None
    return (
        f"The customer did not say {' and '.join(missing)}. Ask, and offer two or three free "
        "hours. If they left it to you, call it again."
    )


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
