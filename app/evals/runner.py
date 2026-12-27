"""Plays a scenario and says where it went wrong."""

import asyncio
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from pydantic_ai.exceptions import FallbackExceptionGroup
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings

from app.data import Database, LocalCatalogue, VisitBook
from app.llm import ModelChain
from app.nlu import detect_language, plain
from app.orchestration.service import ChatReply, ChatService
from app.orchestration.state import ConversationState
from config import Settings

from .scenarios import Scenario, Step

# Friday, December 25, 2026, 15:00 in Miami. Fixed, so that "tuesday" always means the same day.
NOW = datetime(2026, 12, 25, 20, 0, tzinfo=UTC)

# In seconds. A limit per minute is over by then, and a refused key or the quota of a day is not.
LONGEST_WAIT = 90
MESSAGE_LIMIT = 300


class PatientModel(WrapperModel):
    """Waits when the provider asks for time, so that the model is judged and not its limits."""

    def __init__(self, chain: ModelChain, model: Model) -> None:
        super().__init__(model)
        self._chain = chain
        self.problem = ""
        self.waited = 0.0

    def rest(self) -> float:
        """Return how many seconds are left until the model can be called."""
        return min(self._chain.board.seconds_resting(key) for key in self._chain.configured)

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        """Call the model as many times as it asks to be called again."""
        while True:
            try:
                return await super().request(messages, model_settings, model_request_parameters)
            except FallbackExceptionGroup as error:
                self.problem = str(error.exceptions[-1])
                if not 0 < (seconds := self.rest()) <= LONGEST_WAIT:
                    raise
            self.waited += seconds
            await asyncio.sleep(seconds)


@dataclass
class Report:
    """The result of one scenario."""

    name: str
    failures: list[str] = field(default_factory=list)
    model_calls: int = 0
    refused_calls: int = 0
    tokens: int = 0
    seconds: float = 0
    answered_by_rules: int = 0
    guardrails: int = 0


def new_chat(settings: Settings, chain: ModelChain) -> ChatService:
    """Return a chat with the local catalogue, an empty database and a fixed date."""
    if chain.model is not None:
        chain.model = PatientModel(chain, chain.model)
        settings = settings.model_copy(update={"turn_timeout_seconds": MESSAGE_LIMIT})
    database = Database(":memory:")
    visits = VisitBook(settings, database, clock=lambda: NOW)
    return ChatService(settings, database, {"mock": LocalCatalogue()}, visits, chain)


def _check(step: Step, reply: ChatReply, state: ConversationState) -> list[str]:
    wrong = []
    text = plain(reply.message.content)
    if step.agent and reply.message.agent != step.agent:
        wrong.append(f"answered by {reply.message.agent}, expected {step.agent}")
    for name, expected in step.criteria.items():
        if (found := getattr(state.criteria, name)) != expected:
            wrong.append(f"{name} is {found!r}, expected {expected!r}")
    if step.results is not None and bool(reply.results) != step.results:
        wrong.append(f"showed {len(reply.results)} listings")
    if step.selected and state.selected_id != state.result_id(step.selected):
        wrong.append(f"the chosen listing is not number {step.selected}")
    if step.draft is not None:
        draft = state.visit_draft
        found = f"{draft.day} {draft.at:%H:%M}" if draft else ""
        if found != step.draft:
            wrong.append(f"the visit is {found or 'empty'}, expected {step.draft or 'empty'}")
    if step.says and not re.search(step.says, text):
        wrong.append(f"the answer lacks /{step.says}/")
    if step.never and re.search(step.never, text):
        wrong.append(f"the answer has /{step.never}/")
    if (language := detect_language(reply.message.content)) and language != state.language:
        wrong.append(f"answered in {language}, expected {state.language}")
    return wrong


async def play(chat: ChatService, scenario: Scenario, pause: float = 0) -> Report:
    """Run a conversation and collect what went wrong.

    It goes on after a wrong answer, but not without the model: the rules would answer for it.
    """
    report = Report(scenario.name)
    model = chat.chain.model if isinstance(chat.chain.model, PatientModel) else None
    reply = await chat.start(
        mode="mock",
        language=scenario.language,
        agent=scenario.agent,
        property_id=scenario.property_id,
    )
    for number, step in enumerate(scenario.steps, 1):
        await asyncio.sleep(pause)
        if model:
            model.problem, model.waited = "", 0
        reply = await chat.chat(reply.session_id, step.say)
        trace = chat.traces.latest(1)[0]
        answered = [call for call in trace["model_calls"] if call["error"] is None]
        report.model_calls += len(answered)
        report.refused_calls += len(trace["model_calls"]) - len(answered)
        report.tokens += sum(call["input_tokens"] + call["output_tokens"] for call in answered)
        report.seconds += trace["seconds"] - (model.waited if model else 0)
        report.answered_by_rules += reply.answered_by == "rules"
        report.guardrails += len(trace["guardrails"])
        if model and reply.answered_by == "rules":
            why = model.problem or ", ".join(trace["problems"] + trace["guardrails"])
            report.failures.append(f"step {number} ({step.say!r}): no answer of the model. {why}")
            if model.rest() > LONGEST_WAIT:
                break
            continue
        for problem in _check(step, reply, chat.load(reply.session_id)):
            report.failures.append(
                f"step {number} ({step.say!r}): {problem}. Answer: {reply.message.content!r}"
            )
    return report
