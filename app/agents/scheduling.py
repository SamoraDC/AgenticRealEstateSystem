"""Mike prepares visits."""

from datetime import date, time

from pydantic_ai import ModelRetry, ToolOutput

from app.data import VisitProblem
from app.orchestration.state import VisitDraft
from app.tools import doubt, free_hours, propose_visit, read_when

from .base import Context, Outcome, make_agent

_WHICH_ONE = (
    "No listing is chosen yet, so there are no hours to offer. Ask which result they want to visit."
)


async def check_day(ctx: Context, day: date) -> str:
    """Return the free hours of a day that is not in the context.

    Args:
        ctx: The current run.
        day: The day, as YYYY-MM-DD.
    """
    deps = ctx.deps
    with deps.trace.tool(deps.agent, "check_day", {"day": str(day)}) as call:
        if deps.listing is None:
            call.result = "no listing"
            return _WHICH_ONE
        try:
            hours = free_hours(deps, day)
        except VisitProblem as problem:
            call.result = problem.code
            return str(problem)
        call.result = f"{len(hours)} free hours"
    if not hours:
        return f"No hour is free on {day:%A}, {day}."
    return f"Free on {day:%A}, {day}: {', '.join(f'{hour:%H:%M}' for hour in hours)}."


def prepare_visit(ctx: Context, day: date, hour: str) -> VisitDraft:
    """Open the visit form for the customer, with the day and the hour already filled in.

    Args:
        ctx: The current run.
        day: The day, as YYYY-MM-DD.
        hour: The hour in the 24-hour clock, as HH:MM.
    """
    deps = ctx.deps
    with deps.trace.tool(deps.agent, "prepare_visit", {"day": str(day), "hour": hour}) as call:
        try:
            at = time.fromisoformat(hour)
            if deps.listing:
                deps.visits.check(deps.listing, day, at)
            # The model has one chance to think again. If it insists, it may know better than the
            # rules, and the customer still reviews the form.
            if not ctx.last_attempt and (reason := doubt(deps, day, at)):
                deps.trace.guardrails.append("visit")
                call.result = "not what the customer said"
                raise ModelRetry(reason)
            draft = propose_visit(deps, day, at)
        except VisitProblem as problem:
            call.result = problem.code
            raise ModelRetry(f"{problem} Offer the customer a free hour.") from problem
        except ValueError as error:
            call.result = "invalid hour"
            raise ModelRetry("Write the hour as HH:MM, for example 14:00.") from error
        call.result = "form ready"
    return draft


scheduling_agent = make_agent(
    "scheduling_agent", tools=[check_day], outputs=[ToolOutput(prepare_visit, name="prepare_visit")]
)


@scheduling_agent.output_validator
def offer_real_hours(ctx: Context, output: Outcome) -> Outcome:
    """Refuse days and hours in a text when there is no listing to take them from."""
    deps = ctx.deps
    if deps.listing or not isinstance(output, str) or not any(read_when(deps, output)):
        return output
    deps.trace.guardrails.append("visit")
    raise ModelRetry(_WHICH_ONE)


@scheduling_agent.output_validator
def use_the_hour(ctx: Context, output: Outcome) -> Outcome:
    """Refuse a text when the customer has just given a day and an hour that are free.

    The weaker free models tend to ask again. If this one insists, the rules open the form.
    """
    deps = ctx.deps
    day, at = read_when(deps)
    if not isinstance(output, str) or deps.listing is None or day is None or at is None:
        return output
    try:
        deps.visits.check(deps.listing, day, at)
    except VisitProblem:
        return output  # the text explains why not
    draft = deps.state.visit_draft
    if draft and (draft.day, draft.at) == (day, at):
        return output
    deps.trace.guardrails.append("visit")
    raise ModelRetry(
        f"The customer asked for {day} at {at:%H:%M}, which is free. Call prepare_visit."
    )
