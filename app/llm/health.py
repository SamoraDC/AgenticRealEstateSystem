"""Remembers which models are resting, and for how long.

Free tiers answer "429" many times a day. Asking a model that just refused wastes time and, in
some providers, quota. So each refusal puts the model to rest for as long as the provider asks.
"""

import re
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
    ModelHTTPError,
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
_DAILY = re.compile(r"per[- ]day|\bdaily\b", re.IGNORECASE)


def _day_is_over(error: ModelAPIError) -> bool:
    return isinstance(error, ModelQuotaExceededError) or (
        isinstance(error, ModelRateLimitError) and bool(_DAILY.search(str(error.body)))
    )


def _model_is_gone(error: ModelAPIError) -> bool:
    """Tell whether the model was retired. Groq says it with a 400, Cloudflare with a 400 or 410."""
    return (
        isinstance(error, ModelNotFoundError)
        or (isinstance(error, ModelHTTPError) and error.status_code == 410)
        or error.provider_error_code == "model_decommissioned"
        or "no such model" in str(error.body).lower()
    )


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
        provider = key.partition(":")[0]
        if _day_is_over(error):
            # Google asks for a few seconds even then, and would refuse again until midnight.
            asked = None if provider == "google" else error.retry_after
            return min(asked or self._seconds_to_reset(provider), _DAY), "quota used up"
        if isinstance(error, ModelRateLimitError):
            return min(error.retry_after or 60, _DAY), "rate limit reached"
        if isinstance(error, ModelAuthenticationError):
            return _DAY, "the provider refused the key"
        if _model_is_gone(error):
            return _DAY, "the model is not available"
        if isinstance(
            error,
            ModelConnectionError | ModelRequestTimeout | ModelServerError | ModelUnavailableError,
        ):
            return error.retry_after or 30, "the provider did not respond"
        return 0, "the provider rejected one request"

    def _seconds_to_reset(self, provider: str) -> float:
        now = datetime.fromtimestamp(self._clock(), ZoneInfo(_RESET_ZONE.get(provider, "UTC")))
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return midnight.timestamp() - now.timestamp()
