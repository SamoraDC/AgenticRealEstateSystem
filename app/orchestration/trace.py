"""What happened in each turn, so that a strange answer can be explained afterwards."""

import secrets
import time
from collections import Counter, deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.llm import OFFLINE, ModelCall


@dataclass
class ToolCall:
    """One use of a tool, with a summary of what it returned."""

    agent: str
    name: str
    arguments: dict[str, Any]
    result: str
    seconds: float = 0


@dataclass
class AgentRun:
    """One agent working on the message, and the size of what it was given to read."""

    agent: str
    prompt_tokens: dict[str, int] = field(default_factory=dict)
    answered_by: str | None = None


@dataclass
class TurnTrace:
    """The path of one customer message through the system. It keeps no message text."""

    session: str
    id: str = field(default_factory=lambda: secrets.token_hex(4))
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    route: dict[str, str] = field(default_factory=dict)
    runs: list[AgentRun] = field(default_factory=list)
    handoffs: list[dict[str, str]] = field(default_factory=list)
    model_calls: list[ModelCall] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)
    guardrails: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    seconds: float = 0

    @property
    def answered_by(self) -> str | None:
        """Return the model that wrote the final answer, or "offline"."""
        return self.runs[-1].answered_by if self.runs else None

    @contextmanager
    def tool(self, agent: str, name: str, arguments: dict[str, Any]) -> Iterator[ToolCall]:
        """Time a tool and record it even if it fails."""
        call = ToolCall(agent, name, arguments, result="failed")
        started = time.perf_counter()
        self.tool_calls.append(call)
        try:
            yield call
        finally:
            call.seconds = time.perf_counter() - started

    def to_dict(self) -> dict[str, Any]:
        """Return the trace ready for JSON."""
        return asdict(self) | {
            "started_at": self.started_at.isoformat(),
            "answered_by": self.answered_by,
        }


class TraceLog:
    """The latest turns, and totals since the process started."""

    def __init__(self, size: int = 200) -> None:
        self._turns: deque[TurnTrace] = deque(maxlen=size)
        self._totals: Counter[str] = Counter()
        self.started_at = datetime.now(UTC)

    def add(self, trace: TurnTrace) -> None:
        """Keep a finished turn."""
        self._turns.append(trace)
        self._totals.update(
            {
                "turns": 1,
                "offline_turns": trace.answered_by == OFFLINE,
                "model_calls": sum(call.error is None for call in trace.model_calls),
                "failed_model_calls": sum(call.error is not None for call in trace.model_calls),
                "handoffs": len(trace.handoffs),
                "guardrails": len(trace.guardrails),
                "input_tokens": sum(call.input_tokens for call in trace.model_calls),
                "cached_tokens": sum(call.cached_tokens for call in trace.model_calls),
                "output_tokens": sum(call.output_tokens for call in trace.model_calls),
                f"route_{trace.route.get('source', 'none')}": 1,
            }
        )

    def latest(self, count: int = 50) -> list[dict[str, Any]]:
        """Return the newest turns first."""
        return [trace.to_dict() for trace in reversed(self._turns)][:count]

    def totals(self) -> dict[str, int]:
        """Return the counters since the process started."""
        return dict(self._totals)

    def durations(self) -> list[float]:
        """Return the duration of the turns still kept, oldest first."""
        return [trace.seconds for trace in self._turns]
