"""Emma explains one listing."""

from pydantic_ai import ModelRetry

from . import facts
from .base import Context, make_agent


async def look_up_result(ctx: Context, result_number: int) -> str:
    """Read all the facts of another result on screen, to compare it with the chosen listing.

    Args:
        ctx: The current run.
        result_number: Number of the listing among the results on screen.
    """
    deps = ctx.deps
    with deps.trace.tool(deps.agent, "look_up_result", {"result_number": result_number}) as call:
        listing = deps.results.get(deps.state.result_id(result_number) or "")
        if listing is None:
            call.result = "no such result"
            raise ModelRetry(f"There is no result {result_number} on screen.")
        call.result = listing.formatted_address
        return facts.full(listing, deps.visits.now(listing).date(), deps.state.language)


property_agent = make_agent("property_agent", tools=[look_up_result])
