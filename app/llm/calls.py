"""Record of the model calls made during one turn, including the ones that failed."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class ModelCall:
    """One request to a provider."""

    model: str
    seconds: float
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


_calls: ContextVar[list[ModelCall] | None] = ContextVar("model_calls", default=None)


@contextmanager
def recorded_calls(calls: list[ModelCall]) -> Iterator[None]:
    """Append to ``calls`` every request made inside the block."""
    token = _calls.set(calls)
    try:
        yield
    finally:
        _calls.reset(token)


def record(call: ModelCall) -> None:
    """Add a call to the record of the current turn, if there is one."""
    calls = _calls.get()
    if calls is not None:
        calls.append(call)
