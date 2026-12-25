"""Remembers which models are resting, and for how long.

Free tiers answer "429" many times a day. Asking a model that just refused wastes time and, in
some providers, quota. So each refusal puts the model to rest for as long as the provider asks.
"""

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelNotFoundError,
    ModelQuotaExceededError,
    ModelRateLimitError,
    ModelRequestTimeout,
    ModelServerError,
    ModelUnavailableError,
)
from pydantic_ai.usage import RequestUsage

_DAY = 24 * 3600
_RESET_ZONE = {"google": "America/Los_Angeles"}  # the others reset at midnight UTC


@dataclass
class ModelHealth:
    """What happened with one model since the process started."""

    key: str
    answers: int = 0
    failures: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    last_latency: float | None = None
    resting_until: float = 0
    reason: str | None = None


class HealthBoard:
    """Health of every model of the chain."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._models: dict[str, ModelHealth] = {}

    def add(self, key: str) -> None:
        """Start tracking a model."""
        self._models[key] = ModelHealth(key)

    def seconds_resting(self, key: str) -> float:
        """Return how long the model still has to rest. Zero means it can be called."""
        return max(0.0, self._models[key].resting_until - self._clock())

    def answered(self, key: str, usage: RequestUsage, latency: float) -> None:
        """Record an answer."""
        model = self._models[key]
        model.answers += 1
        model.input_tokens += usage.input_tokens
        model.cached_tokens += usage.cache_read_tokens
        model.output_tokens += usage.output_tokens
        model.last_latency = latency
        model.reason = None

    def failed(self, key: str, error: ModelAPIError) -> None:
        """Record a failure and decide whether the model must rest."""
        model = self._models[key]
        model.failures += 1
        seconds, model.reason = self._rest(key, error)
        model.resting_until = max(model.resting_until, self._clock() + seconds)

    def snapshot(self) -> list[dict[str, Any]]:
        """Return the health of all models, for the dashboard."""
        rows = []
        for model in self._models.values():
            row = asdict(model)
            del row["resting_until"]
            rows.append(row | {"resting_seconds": round(self.seconds_resting(model.key))})
        return rows

    def _rest(self, key: str, error: ModelAPIError) -> tuple[float, str]:
        daily = "per-day" in str(error.body).lower() or "per day" in str(error.body).lower()
        if isinstance(error, ModelQuotaExceededError) or (
            isinstance(error, ModelRateLimitError) and daily
        ):
            seconds = error.retry_after or self._seconds_to_reset(key.partition(":")[0])
            return min(seconds, _DAY), "daily quota used"
        if isinstance(error, ModelRateLimitError):
            return min(error.retry_after or 60, _DAY), "rate limit reached"
        if isinstance(error, ModelAuthenticationError):
            return _DAY, "the provider refused the key"
        if isinstance(error, ModelNotFoundError):
            return _DAY, "the model is not available"
        if isinstance(
            error,
            ModelConnectionError | ModelRequestTimeout | ModelServerError | ModelUnavailableError,
        ):
            return error.retry_after or 30, "the provider did not answer"
        return 0, "the provider rejected one request"

    def _seconds_to_reset(self, provider: str) -> float:
        now = datetime.fromtimestamp(self._clock(), ZoneInfo(_RESET_ZONE.get(provider, "UTC")))
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return midnight.timestamp() - now.timestamp()
