"""Alex finds listings."""

from pydantic_ai import ModelRetry

from app.data import DataSourceError
from app.tools import SearchReport, SearchRequest, run_search

from . import facts
from .base import Context, make_agent


def describe(report: SearchReport) -> str:
    """Write the result of a search for the model."""
    applied, unchecked = report.by_evidence()
    used = facts.filters(applied)
    if report.total == 0:
        lines = [f"No listing matches. Filters: {used}."]
        if report.known_areas:
            lines.append(f"The catalogue only covers: {', '.join(report.known_areas)}.")
        if report.without_filter:
            counts = ", ".join(f"{name}: {n}" for name, n in report.without_filter.items())
            lines.append(f"Listings found by dropping one filter: {counts}.")
        elif not report.known_areas:
            lines.append("Suggest changing more than one filter.")
        return "\n".join(lines)
    if not report.listings:
        return f"There are no more results. All {report.total} are already on screen."
    lines = [
        f"{report.total} listings match. Filters: {used}.",
        f"Now on screen, {report.order} first:",
        *(facts.one_line(n, p) for n, p in enumerate(report.listings, report.first_number)),
    ]
    if report.total > report.last_number:
        lines.append(f"{report.total - report.last_number} more can be shown.")
    if report.not_checked:
        lines.append(
            "The source does not publish this, so it was not checked: "
            f"{facts.filters(unchecked)}. Tell the customer."
        )
    return "\n".join(lines)


async def search_properties(ctx: Context, request: SearchRequest) -> str:
    """Search listings, starting from the filters already in use."""
    deps = ctx.deps
    arguments = request.model_dump(mode="json", exclude_defaults=True)
    with deps.trace.tool(deps.agent, "search_properties", arguments) as call:
        try:
            report = await run_search(deps, request)
        except DataSourceError as error:
            call.result = str(error)
            return f"The search did not run: {error} Tell the customer. Do not try the same search."
        except ValueError as error:
            call.result = "invalid filters"
            raise ModelRetry(f"Invalid filters: {error}") from error
        call.result = f"{report.total} found, {len(report.listings)} shown"
    return describe(report)


search_agent = make_agent("search_agent", tools=[search_properties])
