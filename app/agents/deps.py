"""What an agent can reach while it works on one message."""

from dataclasses import dataclass, field

from app.data import PropertySource, VisitBook
from app.models import Appointment, Property
from app.orchestration.state import AgentName, ConversationState
from app.orchestration.trace import TurnTrace
from config import Settings


@dataclass
class AgentDeps:
    """The state it shares with its colleagues, the services, and facts read for this turn."""

    agent: AgentName
    message: str
    state: ConversationState
    source: PropertySource
    visits: VisitBook
    settings: Settings
    trace: TurnTrace
    came_from: AgentName | None = None
    already_ran: tuple[AgentName, ...] = ()

    # Read from the source by :meth:`load`, never taken from what another agent wrote.
    listing: Property | None = None
    results: dict[str, Property] = field(default_factory=dict)
    similar: list[Property] = field(default_factory=list)
    requested: list[Appointment] = field(default_factory=list)

    seen: str = ""  # everything the model was given to read
    shown: list[int] = field(default_factory=list)  # numbers of the results found in this turn

    async def load(self) -> "AgentDeps":
        """Read again the facts behind the references kept in the state."""
        self.results = await self.source.known(self.state.result_ids)
        self.listing, self.similar = None, []
        if self.state.selected_id:
            self.listing = await self.source.get(self.state.selected_id)
        if self.listing:
            self.similar = await self.source.similar(self.listing)
        visits = [self.visits.get(visit_id) for visit_id in self.state.visit_ids]
        self.requested = [visit for visit in visits if visit]
        return self

    @property
    def handoffs_left(self) -> int:
        """Return how many times this message can still change hands."""
        return self.settings.max_handoffs_per_turn - len(self.already_ran)
