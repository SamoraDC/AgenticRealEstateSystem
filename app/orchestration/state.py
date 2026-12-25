"""The memory shared by the agents of one conversation.

Agents never tell each other facts in prose, because each retelling is a chance to get them wrong.
They leave references here (filters, result numbers, the chosen listing, the visit draft) and
whoever acts next reads the facts again from the source.
"""

from datetime import UTC, date, datetime, time
from typing import Literal, get_args

from pydantic import BaseModel, Field

from app.data.source import SortOrder
from app.models import SearchCriteria
from app.models.base import ApiModel
from app.nlu import Language
from config.settings import DataMode

AgentName = Literal["search_agent", "property_agent", "scheduling_agent"]
AGENT_NAMES: tuple[AgentName, ...] = get_args(AgentName)
DISPLAY_NAMES: dict[AgentName, str] = {
    "search_agent": "Alex",
    "property_agent": "Emma",
    "scheduling_agent": "Mike",
}


class Message(ApiModel):
    """One line of the conversation, as the customer sees it."""

    role: Literal["user", "assistant"]
    content: str
    agent: AgentName | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class VisitDraft(ApiModel):
    """A time the customer chose. It becomes a request only when the form is sent."""

    property_id: str
    day: date
    at: time


class RequestedVisit(BaseModel):
    """A form that was sent. Contact details never enter the conversation."""

    property_id: str
    address: str
    day: date
    at: time


class ConversationState(BaseModel):
    """Everything that survives from one message to the next."""

    session_id: str
    data_mode: DataMode = "mock"
    language: Language = "en"
    active_agent: AgentName = "search_agent"
    dialogue: list[Message] = Field(default_factory=list)

    # Written by the search
    criteria: SearchCriteria = Field(default_factory=SearchCriteria)
    order: SortOrder = "cheapest"
    wishes: list[str] = Field(default_factory=list)
    result_ids: list[str] = Field(default_factory=list)
    total_found: int = 0

    # Written by the choice of a listing and by the calendar
    selected_id: str | None = None
    visit_draft: VisitDraft | None = None
    visits: list[RequestedVisit] = Field(default_factory=list)

    def result_id(self, number: int) -> str | None:
        """Return the listing shown with this number."""
        return self.result_ids[number - 1] if 1 <= number <= len(self.result_ids) else None

    def number_of(self, property_id: str) -> int | None:
        """Return the number with which a listing was shown."""
        return self.result_ids.index(property_id) + 1 if property_id in self.result_ids else None

    def select(self, property_id: str) -> None:
        """Choose a listing. A visit drafted for another one no longer makes sense."""
        if self.visit_draft and self.visit_draft.property_id != property_id:
            self.visit_draft = None
        self.selected_id = property_id
