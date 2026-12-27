"""The conversation as the rest of the application sees it: start, send a message, read, end."""

import asyncio
import hashlib
import logging
import secrets
from collections.abc import Mapping
from datetime import date, time
from typing import Literal
from weakref import WeakValueDictionary

from pydantic import Field

from app.agents.guardrails import redact
from app.data import Database, DataSourceUnavailable, PropertySource, VisitBook
from app.llm import OFFLINE, ModelChain, recorded_calls
from app.models import Appointment, Property
from app.models.base import ApiModel
from app.nlu import parse_offer
from app.texts.replies import suggestions, visit_sent, welcome
from app.tools.search import PAGE
from config import Settings
from config.settings import DataMode

from .router import Action
from .sessions import SessionStore
from .state import DISPLAY_NAMES, AgentName, ConversationState, Message, VisitDraft
from .swarm import TurnServices, run_turn
from .trace import TraceLog, TurnTrace

logger = logging.getLogger(__name__)


class SessionNotFound(Exception):
    """The conversation does not exist or expired."""


class ListingNotFound(Exception):
    """The listing does not exist in the source of this conversation."""


class HandoffInfo(ApiModel):
    """A change of agent, as shown in the chat."""

    source: str
    target: str


class ResultCard(ApiModel):
    """A listing with the number used to talk about it."""

    number: int
    listing: Property


class ChatReply(ApiModel):
    """Everything the interface needs to draw after a message."""

    session_id: str
    message: Message
    agent_name: str
    handoffs: list[HandoffInfo] = Field(default_factory=list)
    results: list[ResultCard] = Field(default_factory=list)
    total_found: int = 0
    selected: Property | None = None
    visit_draft: VisitDraft | None = None
    suggestions: list[str] = Field(default_factory=list)
    answered_by: Literal["model", "rules"] = "rules"


class ChatService:
    """Keeps the conversations and runs one message of each at a time."""

    def __init__(
        self,
        settings: Settings,
        database: Database,
        sources: Mapping[DataMode, PropertySource],
        visits: VisitBook,
        chain: ModelChain,
    ) -> None:
        self.settings = settings
        self.sources = sources
        self.visits = visits
        self.chain = chain
        self.traces = TraceLog()
        self.sessions = SessionStore(database, settings.session_ttl_hours)
        self._locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    def source(self, mode: DataMode) -> PropertySource:
        """Return where the listings of a mode come from."""
        if mode not in self.sources:
            raise DataSourceUnavailable("Live listings need RENTCAST_API_KEY in the .env file.")
        return self.sources[mode]

    async def start(
        self,
        *,
        mode: DataMode,
        agent: AgentName = "search_agent",
        property_id: str | None = None,
    ) -> ChatReply:
        """Open a conversation, optionally about a listing, and welcome the customer."""
        source = self.source(mode)
        listing = await self._listing(source, property_id) if property_id else None
        state = ConversationState(
            session_id=secrets.token_urlsafe(16),
            data_mode=mode,
            active_agent=agent if listing else "search_agent",
            selected_id=listing.id if listing else None,
        )
        days = self.visits.next_open_days(listing, 3) if listing else []
        text = welcome(state.active_agent, listing, days)
        state.dialogue.append(Message(role="assistant", content=text, agent=state.active_agent))
        self.sessions.save(state)
        return await self._reply(state, source)

    async def chat(self, session_id: str, message: str, action: Action | None = None) -> ChatReply:
        """Answer a message. The conversation is saved only when there is an answer."""
        async with self._locks.setdefault(session_id, asyncio.Lock()):
            before = self.load(session_id)
            source = self.source(before.data_mode)
            if action and action.property_id:
                await self._listing(source, action.property_id)

            message = redact(message.strip())
            trace = TurnTrace(session=hashlib.sha256(session_id.encode()).hexdigest()[:8])
            services = TurnServices(source, self.visits, self.chain, self.settings, trace)
            try:
                with recorded_calls(trace.model_calls):
                    turn = await run_turn(before, message, action, services)
            finally:
                self.traces.add(trace)

            state = turn["conversation"]
            state.dialogue += [
                Message(role="user", content=message),
                Message(role="assistant", content=turn["reply"], agent=state.active_agent),
            ]
            self.sessions.save(state)
            return await self._reply(state, source, trace=trace, shown=turn["shown"])

    async def visit_requested(self, session_id: str, visit: Appointment) -> None:
        """Tell the agents that the form was sent, so that nobody offers it again."""
        async with self._locks.setdefault(session_id, asyncio.Lock()):
            state = self.sessions.load(session_id)
            if state is None:
                return  # the visit is valid even if the conversation expired
            state.select(visit.property_id)
            state.visit_ids.append(visit.id)
            state.visit_draft, state.active_agent = None, "scheduling_agent"
            text = visit_sent(visit)
            state.dialogue.append(Message(role="assistant", content=text, agent="scheduling_agent"))
            self.sessions.save(state)

    async def resume(self, session_id: str) -> tuple[ConversationState, ChatReply]:
        """Return a conversation as it was left, to reopen it after a reload."""
        state = self.load(session_id)
        numbers = (
            range(1, len(state.result_ids) + 1) if state.active_agent == "search_agent" else []
        )
        return state, await self._reply(
            state, self.source(state.data_mode), shown=list(numbers)[-PAGE:]
        )

    def load(self, session_id: str) -> ConversationState:
        """Return a conversation, or raise :class:`SessionNotFound`."""
        state = self.sessions.load(session_id)
        if state is None:
            raise SessionNotFound
        return state

    def end(self, session_id: str) -> None:
        """Forget a conversation, or raise :class:`SessionNotFound`."""
        if not self.sessions.delete(session_id):
            raise SessionNotFound

    # Helpers

    async def _listing(self, source: PropertySource, property_id: str) -> Property:
        listing = await source.get(property_id)
        if listing is None:
            raise ListingNotFound
        return listing

    def _times_to_suggest(
        self, state: ConversationState, listing: Property
    ) -> list[tuple[date, time]]:
        """Return the times of the last answer, or else one free hour in each of the next days."""

        def free(day: date) -> list[time]:
            slots = self.visits.slots(listing, day)
            return [time.fromisoformat(slot.time) for slot in slots if slot.available]

        offer = parse_offer(state.dialogue[-1].content, self.visits.now(listing).date())
        if offered := [(day, at) for day, at in offer if at in free(day)]:
            return offered[:3]
        found = []
        for position, day in enumerate(self.visits.next_open_days(listing, 3)):
            hours = free(day)
            found.append((day, hours[(position * 3) % len(hours)]))
        return found

    async def _reply(
        self,
        state: ConversationState,
        source: PropertySource,
        *,
        trace: TurnTrace | None = None,
        shown: list[int] | None = None,
    ) -> ChatReply:
        known = await source.known([*state.result_ids, *filter(None, [state.selected_id])])
        selected = known.get(state.selected_id or "")
        visiting = selected if state.active_agent == "scheduling_agent" else None
        requested = [visit for key in state.visit_ids if (visit := self.visits.get(key))]
        cards = []
        for number in shown or []:
            listing = known.get(state.result_id(number) or "")
            if listing:
                cards.append(ResultCard(number=number, listing=listing))
        by_model = trace is not None and trace.answered_by not in (None, OFFLINE)
        return ChatReply(
            session_id=state.session_id,
            message=state.dialogue[-1],
            agent_name=DISPLAY_NAMES[state.active_agent],
            handoffs=[
                HandoffInfo(source=_name(item["from"]), target=_name(item["to"]))
                for item in (trace.handoffs if trace else [])
            ],
            results=cards,
            total_found=state.total_found,
            selected=selected,
            visit_draft=state.visit_draft,
            suggestions=suggestions(
                state,
                self._times_to_suggest(state, visiting) if visiting else [],
                requested=any(
                    visit.property_id == state.selected_id and visit.status == "pending"
                    for visit in requested
                ),
            ),
            answered_by="model" if by_model else "rules",
        )


def _name(agent: str) -> str:
    return DISPLAY_NAMES[agent]  # type: ignore[index]
