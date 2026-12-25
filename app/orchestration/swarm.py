"""The graph that takes one message from the router to an answer.

    router -> Alex | Emma | Mike -> (handoff to a colleague) -> end

Agents work on a copy of the conversation. If a model fails halfway, its copy is discarded and the
rules answer from the state as it was, so half a search or half a booking never survives.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic_ai import UsageLimits
from pydantic_ai.exceptions import AgentRunError, FallbackExceptionGroup

from app.agents.base import Outcome
from app.agents.context import build_prompt, tokens
from app.agents.deps import AgentDeps
from app.agents.prompts import INSTRUCTIONS
from app.agents.property import property_agent
from app.agents.scheduling import scheduling_agent
from app.agents.search import search_agent
from app.data import PropertySource, VisitBook
from app.llm import OFFLINE, ModelChain
from app.offline import offline_answer
from app.texts.replies import visit_ready
from app.tools import Handoff, resolve_listing
from config import Settings

from .router import Action, choose_route
from .state import AGENT_NAMES, AgentName, ConversationState, VisitDraft
from .trace import AgentRun, TurnTrace

logger = logging.getLogger(__name__)

AGENTS = {agent.name: agent for agent in (search_agent, property_agent, scheduling_agent)}
LIMITS = UsageLimits(request_limit=5, tool_calls_limit=4)


@dataclass
class TurnServices:
    """What the nodes use but do not change."""

    source: PropertySource
    visits: VisitBook
    chain: ModelChain
    settings: Settings
    trace: TurnTrace
    deadline: float = field(default=0)  # in the clock of the event loop


class TurnState(TypedDict):
    """What travels through the graph during one turn."""

    message: str
    action: Action | None
    conversation: ConversationState
    came_from: AgentName | None
    already_ran: tuple[AgentName, ...]
    shown: list[int]
    reply: str


async def _route(state: TurnState, runtime: Runtime[TurnServices]) -> Command[AgentName]:
    conversation = state["conversation"].model_copy(deep=True)
    route = choose_route(conversation, state["message"], state["action"])
    runtime.context.trace.route = {
        "source": route.source,
        "detail": route.detail,
        "agent": route.agent,
    }
    if route.property_id:
        conversation.select(route.property_id)
    conversation.active_agent = route.agent
    return Command(goto=route.agent, update={"conversation": conversation})


async def _ask_model(deps: AgentDeps, services: TurnServices, run: AgentRun) -> Outcome:
    prompt = build_prompt(deps)
    deps.seen = prompt.seen
    run.prompt_tokens = {"instructions": tokens(INSTRUCTIONS[deps.agent]), **prompt.sizes}
    async with asyncio.timeout_at(services.deadline):
        result = await AGENTS[deps.agent].run(
            prompt.message,
            deps=deps,
            model=services.chain.model,
            message_history=prompt.history,
            usage_limits=LIMITS,
        )
    calls = [call.model for call in services.trace.model_calls if call.error is None]
    run.answered_by = calls[-1] if calls else None
    return result.output


async def _answer(
    name: AgentName, state: TurnState, services: TurnServices
) -> tuple[Outcome, AgentDeps]:
    async def fresh() -> AgentDeps:
        deps = AgentDeps(
            agent=name,
            message=state["message"],
            state=state["conversation"].model_copy(deep=True),
            source=services.source,
            visits=services.visits,
            settings=services.settings,
            trace=services.trace,
            came_from=state["came_from"],
            already_ran=state["already_ran"],
        )
        if name != "search_agent" and (listing := resolve_listing(deps, None)):
            deps.state.select(listing)
        return await deps.load()

    run = AgentRun(name)
    services.trace.runs.append(run)
    if services.chain.model is not None:
        deps = await fresh()
        try:
            return await _ask_model(deps, services, run), deps
        except TimeoutError:
            services.trace.problems.append("the models took too long")
        except (AgentRunError, FallbackExceptionGroup) as error:
            services.trace.problems.append(type(error).__name__)
            logger.warning("%s could not answer with a model: %s", name, type(error).__name__)
        except Exception as error:
            # Whatever went wrong with a provider, the customer still gets an answer.
            services.trace.problems.append(type(error).__name__)
            logger.exception("Unexpected failure of a model")
    run.answered_by = OFFLINE
    deps = await fresh()
    return await offline_answer(deps), deps


def _agent_node(
    name: AgentName,
) -> Callable[[TurnState, Runtime[TurnServices]], Awaitable[Command[str]]]:
    async def node(state: TurnState, runtime: Runtime[TurnServices]) -> Command[str]:
        services = runtime.context
        outcome, deps = await _answer(name, state, services)
        update = {"conversation": deps.state, "shown": deps.shown or state["shown"]}
        if isinstance(outcome, Handoff):
            services.trace.handoffs.append(
                {"from": outcome.source, "to": outcome.target, "reason": outcome.reason}
            )
            deps.state.active_agent = outcome.target
            return Command(
                goto=outcome.target,
                update=update | {"came_from": name, "already_ran": (*state["already_ran"], name)},
            )
        if isinstance(outcome, VisitDraft):
            assert deps.listing is not None
            outcome = visit_ready(outcome, deps.listing, deps.state.language)
        return Command(goto=END, update=update | {"reply": outcome})

    return node


def _build() -> StateGraph[TurnState, TurnServices, TurnState, TurnState]:
    graph = StateGraph(TurnState, context_schema=TurnServices)
    graph.add_node("router", _route, destinations=AGENT_NAMES)
    graph.add_edge(START, "router")
    for name in AGENT_NAMES:
        others = tuple(other for other in AGENT_NAMES if other != name)
        graph.add_node(name, _agent_node(name), destinations=(*others, END))
    return graph


SWARM = _build().compile(name="real_estate_swarm")


async def run_turn(
    conversation: ConversationState,
    message: str,
    action: Action | None,
    services: TurnServices,
) -> TurnState:
    """Run one message through the graph and return the state it left."""
    started = time.perf_counter()
    loop = asyncio.get_running_loop()
    services.deadline = loop.time() + services.settings.turn_timeout_seconds
    try:
        return await SWARM.ainvoke(
            TurnState(
                message=message,
                action=action,
                conversation=conversation,
                came_from=None,
                already_ran=(),
                shown=[],
                reply="",
            ),
            context=services,
        )
    finally:
        services.trace.seconds = time.perf_counter() - started
