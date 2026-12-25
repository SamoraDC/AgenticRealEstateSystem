"""Plays a scenario and says where it went wrong."""

import asyncio
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.data import Database, LocalCatalogue, VisitBook
from app.llm import ModelChain
from app.nlu import detect_language, plain
from app.orchestration.service import ChatReply, ChatService
from app.orchestration.state import ConversationState
from config import Settings

from .scenarios import Scenario, Step

# Friday, December 25, 2026, 15:00 in Miami. Fixed, so that "tuesday" always means the same day.
NOW = datetime(2026, 12, 25, 20, 0, tzinfo=UTC)


@dataclass
class Report:
    """The result of one scenario."""

    name: str
    failures: list[str] = field(default_factory=list)
    model_calls: int = 0
    tokens: int = 0
    seconds: float = 0
    answered_by_rules: int = 0
    guardrails: int = 0


def new_chat(settings: Settings, chain: ModelChain) -> ChatService:
    """Return a chat with the local catalogue, an empty database and a fixed date."""
    database = Database(":memory:")
    visits = VisitBook(settings, database, clock=lambda: NOW)
    return ChatService(settings, database, {"mock": LocalCatalogue()}, visits, chain)


def _check(step: Step, reply: ChatReply, state: ConversationState) -> list[str]:
    wrong = []
    text = plain(reply.message.content)
    if reply.message.agent != step.agent:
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
    """Run a conversation to the end, even if a step fails, and collect what went wrong."""
    report = Report(scenario.name)
    reply = await chat.start(
        mode="mock",
        language=scenario.language,
        agent=scenario.agent,
        property_id=scenario.property_id,
    )
    for number, step in enumerate(scenario.steps, 1):
        await asyncio.sleep(pause)
        reply = await chat.chat(reply.session_id, step.say)
        trace = chat.traces.latest(1)[0]
        answered = [call for call in trace["model_calls"] if call["error"] is None]
        report.model_calls += len(answered)
        report.tokens += sum(call["input_tokens"] + call["output_tokens"] for call in answered)
        report.seconds += trace["seconds"]
        report.answered_by_rules += reply.answered_by == "rules"
        report.guardrails += len(trace["guardrails"])
        for problem in _check(step, reply, chat.load(reply.session_id)):
            report.failures.append(
                f"step {number} ({step.say!r}): {problem}. Answer: {reply.message.content!r}"
            )
    return report
