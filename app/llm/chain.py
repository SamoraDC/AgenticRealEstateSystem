"""One model for the agents, made of every free provider that is configured."""

import asyncio
import logging
import time
from typing import Any

from pydantic_ai.exceptions import ModelAPIError, ModelRequestTimeout, ModelUnavailableError
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings

from config import Settings

from .calls import ModelCall, record
from .health import HealthBoard
from .providers import build_model, chain_specs, seconds_allowed

logger = logging.getLogger(__name__)

OFFLINE = "offline"


class TrackedModel(WrapperModel):
    """Skips a model that is resting, limits its time and reports how each call ended."""

    def __init__(self, key: str, wrapped: Model, board: HealthBoard, seconds: float) -> None:
        super().__init__(wrapped)
        self.key = key
        self._board = board
        self._seconds = seconds
        board.add(key)

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        """Call the model, unless it asked for time."""
        if (seconds := self._board.seconds_resting(self.key)) > 0:
            raise ModelUnavailableError(self.model_name, f"{self.key} rests for {seconds:.0f} s")
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._seconds):
                response = await super().request(messages, model_settings, model_request_parameters)
        except TimeoutError as error:
            slow = ModelRequestTimeout(self.model_name, self._seconds)
            self._failed(slow, started)
            raise slow from error
        except ModelAPIError as error:
            self._failed(error, started)
            raise
        seconds, usage = time.perf_counter() - started, response.usage
        self._board.answered(self.key, usage, seconds)
        record(
            ModelCall(
                self.key,
                seconds,
                input_tokens=usage.input_tokens,
                cached_tokens=usage.cache_read_tokens,
                output_tokens=usage.output_tokens,
            )
        )
        return response

    def _failed(self, error: ModelAPIError, started: float) -> None:
        name = type(error).__name__.removeprefix("_HTTP")
        self._board.failed(self.key, error)
        record(ModelCall(self.key, time.perf_counter() - started, error=name))
        logger.warning("%s failed: %s", self.key, name)


class ModelChain:
    """The configured providers in order. With none of them, ``model`` is ``None``."""

    def __init__(
        self,
        settings: Settings,
        *,
        models: list[tuple[str, Model]] | None = None,
        board: HealthBoard | None = None,
    ) -> None:
        self.board = board or HealthBoard()
        if models is None:
            built = [(spec, build_model(spec, settings)) for spec in chain_specs(settings)]
            models = [(spec, model) for spec, model in built if model is not None]
        links = [
            TrackedModel(key, model, self.board, seconds_allowed(key, settings))
            for key, model in models
        ]
        self.configured = [link.key for link in links]
        self.model: Model | None = FallbackModel(*links) if links else None

    def status(self) -> dict[str, Any]:
        """Return what the interface needs to know about the chain."""
        ready = [key for key in self.configured if self.board.seconds_resting(key) == 0]
        return {"configured": self.configured, "next": ready[0] if ready else OFFLINE}

    async def open(self) -> None:
        """Open the HTTP clients of the providers."""
        if self.model is not None:
            await self.model.__aenter__()

    async def close(self) -> None:
        """Close the HTTP clients of the providers."""
        if self.model is not None:
            await self.model.__aexit__(None, None, None)
