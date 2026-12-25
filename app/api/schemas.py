"""What travels between the browser and the API."""

from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.data.source import SortOrder
from app.models import Property, SearchCriteria, TimeSlot
from app.models.base import ApiModel
from app.nlu import Language
from app.orchestration.router import Action
from app.orchestration.service import ChatReply
from app.orchestration.state import AgentName, Message
from config.settings import DataMode

AgentMode = Literal["general", "details", "schedule"]
AGENT_FOR_MODE: dict[AgentMode, AgentName] = {
    "general": "search_agent",
    "details": "property_agent",
    "schedule": "scheduling_agent",
}


T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Every answer has this shape. ``code`` lets the interface translate an error."""

    success: bool = True
    data: T | None = None
    error: str | None = None
    code: str | None = None


# System


class RentCastUsage(ApiModel):
    """Requests of the current month."""

    month: str
    requests: int
    limit: int


class ModeStatus(ApiModel):
    """Whether a source of listings can be used."""

    available: bool
    areas: list[str] = Field(default_factory=list)
    usage: RentCastUsage | None = None


class Health(ApiModel):
    """What the interface needs to know before showing anything."""

    status: Literal["ok"] = "ok"
    default_mode: DataMode
    modes: dict[DataMode, ModeStatus]
    models: list[str]
    next_model: str
    dashboard: bool


# Listings


class ListingSearch(SearchCriteria):
    """Query string of the search. A misspelled filter is an error, never ignored."""

    model_config = ConfigDict(extra="forbid")

    mode: DataMode = "mock"
    order: SortOrder = "cheapest"
    limit: int = Field(24, ge=1, le=100)
    offset: int = Field(0, ge=0)


class ListingPage(ApiModel):
    """A slice of the results and how many there are."""

    items: list[Property]
    total: int
    offset: int
    not_checked: list[str] = Field(default_factory=list)


# Visits


class DaySlots(ApiModel):
    """The hours of a day, or why there are none, and the next days with free hours."""

    slots: list[TimeSlot]
    timezone: str
    closed_code: str | None = None
    closed_reason: str | None = None
    next_open_days: list[str] = Field(default_factory=list)


# Conversations


class StartRequest(ApiModel):
    """Opens a conversation, optionally about a listing."""

    property_id: str | None = Field(None, max_length=200)
    agent_mode: AgentMode = "general"
    language: Language = "en"


class ChatRequest(ApiModel):
    """A message, and the click it came from when there was one."""

    session_id: str = Field(max_length=64)
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    action: Action | None = None


class EndRequest(ApiModel):
    """Forgets a conversation."""

    session_id: str = Field(max_length=64)


class History(ApiModel):
    """A conversation reopened by the browser."""

    session_id: str
    language: Language
    messages: list[Message]
    current: ChatReply
