"""Alex finds listings."""

from pydantic_ai import ModelRetry

from app.data import DataSourceError
from app.models import SearchCriteria
from app.nlu import Language
from app.tools import SearchReport, SearchRequest, correct, run_search

from . import facts
from .base import Context, Outcome, make_agent


def describe(report: SearchReport, corrected: SearchCriteria, language: Language) -> str:
    """Write the result of a search for the model, with the filters that it had misread."""
    if not corrected.active():
        return _result(report, language)
    return (
        f"Corrected by the message: {facts.filters(corrected)}. If the customer did not ask for "
        f'it, search again with "remove".\n{_result(report, language)}'
    )


def _result(report: SearchReport, language: Language) -> str:
    applied, unchecked = report.by_evidence()
    used = facts.filters(applied)
    if report.total == 0:
        lines = [f"No listing matches. Filters: {used}."]
        if report.known_areas:
            lines.append(f"The catalogue only covers: {', '.join(report.known_areas)}.")
        if report.without_filter:
            counts = ", ".join(f"{name}: {n}" for name, n in report.without_filter.items())
            lines.append(f"Listings found by dropping one filter: {counts}.")
            if report.closest_rent:
                rent = facts.usd(report.closest_rent)
                lines.append(f"The rent closest to the limit is {rent}.")
        elif not report.known_areas:
            lines.append("Suggest changing more than one filter.")
        return "\n".join(lines)
    if not report.listings:
        return f"There are no more results. All {report.total} are already on screen."
    lines = [
        f"{report.total} listings match. Filters: {used}.",
        f"Now on screen, {report.order} first:",
        *(
            facts.one_line(n, p, language)
            for n, p in enumerate(report.listings, report.first_number)
        ),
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
    request, corrected = correct(deps.state.criteria, request, deps.message)
    if corrected.active():
        deps.trace.guardrails.append("filters")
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
    return describe(report, corrected, deps.state.language)


search_agent = make_agent("search_agent", tools=[search_properties])


@search_agent.output_validator
def save_the_filters(ctx: Context, output: Outcome) -> Outcome:
    """Refuse a text that comments on a new filter without searching.

    "Both fit your budget" may be true for the listings on screen, but a budget that is not saved
    is forgotten in the next search. A question, such as "is there a pool?", deserves a text.
    """
    deps = ctx.deps
    searched = any(call.name == "search_properties" for call in deps.trace.tool_calls)
    if searched or not isinstance(output, str) or "?" in deps.message:
        return output
    _, stated = correct(deps.state.criteria, SearchRequest(), deps.message)
    if not stated.active():
        return output
    deps.trace.guardrails.append("filters")
    raise ModelRetry(
        "The customer has just given filters that are not in use: "
        f"{facts.filters(stated)}. Call search_properties."
    )
