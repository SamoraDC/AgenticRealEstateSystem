"""Shared pieces of the tests: a fixed clock, scripted models and a ready chat service."""

from collections.abc import Callable
from datetime import UTC, datetime
from functools import cached_property
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.data import Database, LocalCatalogue, PropertySource, VisitBook
from app.llm import HealthBoard, ModelChain
from app.models import Property
from app.orchestration.service import ChatReply, ChatService
from config import Settings

# Friday, December 25, 2026, 15:00 in Miami.
NOW = datetime(2026, 12, 25, 20, 0, tzinfo=UTC)

Step = str | ToolCallPart | Exception | Callable[[list[ModelMessage], AgentInfo], ModelResponse]


def call(tool: str, **arguments: Any) -> ToolCallPart:
    """Script a tool call."""
    return ToolCallPart(tool, arguments)


# The search of "2 quartos em Brickell até 6 mil"
BRICKELL = call(
    "search_properties", city="Brickell", min_bedrooms=2, max_bedrooms=2, max_price=6000
)


class Script:
    """A model that follows a list of steps and remembers what it was asked."""

    def __init__(self, *steps: Step, name: str = "scripted") -> None:
        self.steps = list(steps)
        self.requests: list[tuple[list[ModelMessage], AgentInfo]] = []
        self.model = FunctionModel(self._answer, model_name=name)

    def _answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.requests.append((list(messages), info))
        step = self.steps.pop(0) if self.steps else AssertionError("the script is over")
        if isinstance(step, Exception):
            raise step
        if isinstance(step, str):
            return ModelResponse(parts=[TextPart(step)])
        if isinstance(step, ToolCallPart):
            return ModelResponse(parts=[step])
        return step(messages, info)

    def read(self, request: int = -1) -> str:
        """Return everything the model received in one request, except the instructions."""
        messages, _ = self.requests[request]
        return "\n".join(
            str(part.content)
            for message in messages
            for part in message.parts
            if isinstance(part, UserPromptPart | ToolReturnPart | RetryPromptPart | TextPart)
        )

    def prompt(self, request: int = -1) -> str:
        """Return the message of the customer with its context."""
        messages, _ = self.requests[request]
        prompts = [
            str(part.content)
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, UserPromptPart)
        ]
        return prompts[-1]


class QuietCatalogue(LocalCatalogue):
    """The catalogue as RentCast would publish it: no amenities and no pet rules."""

    @cached_property
    def _listings(self) -> dict[str, Property]:
        unknown = {"amenities": None, "pet_policy": None}
        listings = super()._listings.items()
        return {key: listing.model_copy(update=unknown) for key, listing in listings}


def settings(**values: Any) -> Settings:
    """Return settings that ignore the .env file of whoever runs the tests."""
    return Settings(_env_file=None, **values)


def service(
    *scripts: Script,
    source: PropertySource | None = None,
    board: HealthBoard | None = None,
    **values: Any,
) -> ChatService:
    """Return a chat service in memory, answered by the scripts or, without them, by the rules."""
    config = settings(**values)
    database = Database(":memory:")
    models = [(f"test:{i}", script.model) for i, script in enumerate(scripts, 1)]
    listings = source or LocalCatalogue()
    return ChatService(
        config,
        database,
        {listings.mode: listings},
        VisitBook(config, database, clock=lambda: NOW),
        ModelChain(config, models=models, board=board),
    )


async def say(chat: ChatService, *messages: str, **start: Any) -> ChatReply:
    """Open a conversation, send the messages and return the last reply."""
    reply = await chat.start(mode="mock", language=start.pop("language", "pt"), **start)
    for message in messages:
        reply = await chat.chat(reply.session_id, message)
    return reply
