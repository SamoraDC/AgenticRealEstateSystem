"""The parts that Alex, Emma and Mike have in common."""

from collections.abc import Callable, Sequence
from typing import Any

from pydantic_ai import Agent, ModelRetry, RunContext, ToolOutput
from pydantic_ai.messages import ModelRequest, ToolReturnPart

from app.orchestration.state import AgentName, VisitDraft
from app.tools import CannotHandOver, Handoff, hand_over

from . import guardrails
from .deps import AgentDeps
from .prompts import INSTRUCTIONS

Outcome = str | Handoff | VisitDraft
Context = RunContext[AgentDeps]
Check = Callable[[Context, Outcome], Outcome]


def _transfer(
    ctx: Context, target: AgentName, reason: str, result_number: int | None = None
) -> Handoff:
    deps = ctx.deps
    try:
        return hand_over(deps, target, reason, result_number)
    except CannotHandOver as error:
        with deps.trace.tool(
            deps.agent, f"transfer_to_{target}", {"result": result_number}
        ) as call:
            call.result = f"refused: {error}"
        raise ModelRetry(str(error)) from error


def transfer_to_search_agent(ctx: Context, reason: str) -> Handoff:
    """Pass the message to Alex, who searches for listings.

    Args:
        ctx: The current run.
        reason: What the customer wants, in a few words.
    """
    return _transfer(ctx, "search_agent", reason)


def transfer_to_property_agent(
    ctx: Context, reason: str, result_number: int | None = None
) -> Handoff:
    """Pass the message to Emma, who answers questions about one listing.

    Args:
        ctx: The current run.
        reason: What the customer wants, in a few words.
        result_number: Number of the listing among the results on screen.
    """
    return _transfer(ctx, "property_agent", reason, result_number)


def transfer_to_scheduling_agent(
    ctx: Context, reason: str, result_number: int | None = None
) -> Handoff:
    """Pass the message to Mike, who prepares visits.

    Args:
        ctx: The current run.
        reason: What the customer wants, in a few words.
        result_number: Number of the listing among the results on screen.
    """
    return _transfer(ctx, "scheduling_agent", reason, result_number)


_TRANSFERS: dict[AgentName, Callable[..., Handoff]] = {
    "search_agent": transfer_to_search_agent,
    "property_agent": transfer_to_property_agent,
    "scheduling_agent": transfer_to_scheduling_agent,
}


def check_answer(ctx: Context, output: Outcome) -> Outcome:
    """Send a text to the customer only if it breaks no rule. Transfers pass untouched."""
    if not isinstance(output, str):
        return output
    deps = ctx.deps
    returned = [
        str(part.content)
        for message in ctx.messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]
    reply = guardrails.tidy(output)
    problem = guardrails.review(reply, seen="\n".join([deps.seen, *returned]))
    if problem is None:
        return reply
    deps.trace.guardrails.append(problem.rule)
    raise ModelRetry(problem.fix)


def make_agent(
    name: AgentName,
    *,
    tools: list[Callable[..., Any]],
    outputs: list[ToolOutput[Any]] | None = None,
    checks: Sequence[Check] = (),
) -> Agent[AgentDeps, Outcome]:
    """Create an agent that answers with text or passes the message to a colleague.

    The list of tools never changes during a conversation. A transfer that makes no sense is
    refused when it is called, because hiding the tool would invalidate the provider's cache.

    A refused answer can be corrected only once. The checks of the agent come first, because a
    search that did not run explains the wrong amounts that the common check would complain about.
    """
    transfers = [
        ToolOutput(fn, name=fn.__name__) for target, fn in _TRANSFERS.items() if target != name
    ]
    agent = Agent[AgentDeps, Outcome](
        name=name,
        deps_type=AgentDeps,
        output_type=[str, *(outputs or []), *transfers],
        instructions=INSTRUCTIONS[name],
        tools=tools,
        retries={"tools": 2, "output": 1},
    )
    for check in (*checks, check_answer):
        agent.output_validator(check)
    return agent
