"""Mike prepares visits."""

from datetime import date, time

from pydantic_ai import ModelRetry, ToolOutput

from app.data import VisitProblem
from app.orchestration.state import VisitDraft
from app.tools import free_hours, propose_visit

from .base import Context, make_agent


async def check_day(ctx: Context, day: date) -> str:
    """Return the free hours of a day that is not in the context.

    Args:
        ctx: The current run.
        day: The day, as YYYY-MM-DD.
    """
    deps = ctx.deps
    with deps.trace.tool(deps.agent, "check_day", {"day": str(day)}) as call:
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
            draft = propose_visit(deps, day, time.fromisoformat(hour))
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
