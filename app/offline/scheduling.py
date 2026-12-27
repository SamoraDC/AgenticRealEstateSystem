"""Mike without a model: reads the day and the hour, and offers what is free."""

import re
from datetime import date, time

from app.agents.base import Outcome
from app.agents.deps import AgentDeps
from app.data import VisitProblem
from app.models import Appointment
from app.nlu import parse_period, plain
from app.texts.formats import clock, join, long_date, short_date
from app.tools import CannotHandOver, free_hours, hand_over, propose_visit, read_when

from .property import about_listing

# "What times are available?" is for Mike, although Emma says since when a home is available.
_CALENDAR = re.compile(r"\b(?:times?|hours?|slots?|days?|dates?|calendar|schedule)\b")

_WHY_NOT = {
    "closed": "There are no visits on {day}.",
    "past": "{day} is in the past.",
    "too_soon": "That is too soon, since visits need a few hours of notice.",
    "too_far": "The calendar is not open yet for {day}.",
    "not_offered": "Visits do not start at that time.",
    "taken": "That time was already taken.",
}


def _already_sent(visits: list[Appointment]) -> str:
    when = join(
        [
            f"{long_date(visit.scheduled_date)} at {clock(time.fromisoformat(visit.scheduled_time))}"
            for visit in visits
        ]
    )
    return (
        f"Your request for {when} is waiting for the listing office. To cancel it, open the My "
        "visits page. To add another visit, tell me the day and time."
    )


def _days(deps: AgentDeps, at: time | None = None) -> str:
    assert deps.listing is not None
    days = deps.visits.next_open_days(deps.listing, 10)
    if at and (matching := [day for day in days if at in free_hours(deps, day)]):
        offered = join([short_date(day) for day in matching[:3]])
        return f"At {clock(at)} the next available days are {offered}. Which one do you prefer?"
    offered = join([short_date(day) for day in days[:3]])
    return f"The next available days are {offered}. Which day and time work for you?"


def _hours(day: date, hours: list[time]) -> str:
    offered = join([clock(hour) for hour in hours])
    return f"On {long_date(day)} these times are available: {offered}. Which one do you prefer?"


def _refuse(problem: VisitProblem, day: date) -> str:
    return _WHY_NOT[problem.code].format(day=long_date(day))


async def answer_scheduling(deps: AgentDeps) -> Outcome:
    """Prepare the visit when the day and the hour are known. Otherwise ask for what is missing."""
    state, listing = deps.state, deps.listing
    if listing is None:
        if state.result_ids:
            return (
                "Which of the listings would you like to visit? Tell me its number, from 1 to "
                f"{len(state.result_ids)}."
            )
        return "First we need a listing to visit. Which area and price are you looking for?"

    draft = state.visit_draft
    (day, at), period = read_when(deps), parse_period(deps.message)
    about_time = day or at or period or _CALENDAR.search(plain(deps.message))
    if not about_time and about_listing(deps.message):
        try:
            return hand_over(deps, "property_agent", "question about the listing")
        except CannotHandOver:
            pass
    if draft:  # "make it 3 pm" changes only the hour of the draft
        day, at = day or (draft.day if at else None), at or (draft.at if day else None)

    if day and at:
        with deps.trace.tool(
            deps.agent, "prepare_visit", {"day": str(day), "hour": clock(at)}
        ) as call:
            try:
                visit = propose_visit(deps, day, at)
            except VisitProblem as problem:
                call.result = problem.code
                another_hour = problem.code in ("not_offered", "taken", "too_soon")
                if another_hour and (free := free_hours(deps, day)):
                    return f"{_refuse(problem, day)} {_hours(day, free)}"
                return f"{_refuse(problem, day)} {_days(deps)}"
            call.result = "form ready"
            return visit
    if day:
        try:
            hours = free_hours(deps, day)
        except VisitProblem as problem:
            return f"{_refuse(problem, day)} {_days(deps)}"
        if period:
            hours = [hour for hour in hours if period[0] <= hour < period[1]] or hours
        if hours:
            return _hours(day, hours)
    waiting = [visit for visit in deps.requested if visit.status == "pending"]
    if waiting and at is None:
        return _already_sent(waiting)
    return _days(deps, at)
