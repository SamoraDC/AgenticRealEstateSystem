"""How long each kind of refusal keeps a model out of the chain."""

from datetime import UTC, datetime

import pytest
from pydantic_ai.exceptions import (
    ModelAuthenticationError,
    ModelConnectionError,
    ModelHTTPError,
    ModelNotFoundError,
    ModelQuotaExceededError,
    ModelRateLimitError,
    ModelRequestRejectedError,
    ModelServerError,
)
from pydantic_ai.usage import RequestUsage

from app.llm import HealthBoard

# 18:00 UTC is 10:00 in California, where the Gemini quota resets at midnight.
NOW = datetime(2026, 12, 25, 18, 0, tzinfo=UTC).timestamp()
HOUR = 3600


@pytest.fixture
def clock() -> list[float]:
    return [NOW]


@pytest.fixture
def board(clock) -> HealthBoard:
    board = HealthBoard(clock=lambda: clock[0])
    board.add("groq:a")
    board.add("google:b")
    return board


@pytest.mark.parametrize(
    ("key", "error", "seconds"),
    [
        ("groq:a", ModelRateLimitError("a", "slow down", retry_after=7), 7),
        ("groq:a", ModelRateLimitError("a", "slow down"), 60),
        ("groq:a", ModelQuotaExceededError("a", "no more"), 6 * HOUR),
        ("google:b", ModelQuotaExceededError("b", "no more"), 14 * HOUR),
        (
            "groq:a",
            ModelRateLimitError("a", "x", body={"message": "Limit on requests per day (RPD)"}),
            6 * HOUR,
        ),
        (  # the words of Cloudflare
            "groq:a",
            ModelRateLimitError("a", "x", body={"message": "used up your daily free allocation"}),
            6 * HOUR,
        ),
        # Groq gives requests back along the day. Google asks for seconds even when the day is over.
        ("groq:a", ModelQuotaExceededError("a", "no more", retry_after=864), 864),
        ("google:b", ModelQuotaExceededError("b", "no more", retry_after=14), 14 * HOUR),
        ("groq:a", ModelAuthenticationError("a", "bad key"), 24 * HOUR),
        ("groq:a", ModelNotFoundError("a", "retired"), 24 * HOUR),
        # Groq and Cloudflare do not use 404 for a model that is gone.
        (
            "groq:a",
            ModelHTTPError(400, "a", provider_error_code="model_decommissioned"),
            24 * HOUR,
        ),
        ("groq:a", ModelHTTPError(400, "a", {"message": "No such model @cf/a or task"}), 24 * HOUR),
        ("groq:a", ModelHTTPError(410, "a", {"message": "a was deprecated"}), 24 * HOUR),
        ("groq:a", ModelServerError("a", "oops"), 30),
        ("groq:a", ModelConnectionError("a", "offline"), 30),
        ("groq:a", ModelRequestRejectedError("a", "bad request"), 0),
    ],
)
def test_rests_as_long_as_the_failure_deserves(board, key, error, seconds: float) -> None:
    board.failed(key, error)
    assert board.seconds_resting(key) == pytest.approx(seconds)


def test_comes_back_after_resting(board, clock) -> None:
    board.failed("groq:a", ModelRateLimitError("a", "slow down", retry_after=7))
    clock[0] += 8
    assert board.seconds_resting("groq:a") == 0


def test_adds_up_the_use_of_each_model(board) -> None:
    usage = RequestUsage(input_tokens=1500, cache_read_tokens=1024, output_tokens=40)
    board.answered("groq:a", usage, 0.5)
    board.answered("groq:a", usage, 0.7)
    row = board.snapshot()[0]
    assert (row["answers"], row["input_tokens"], row["cached_tokens"]) == (2, 3000, 2048)
    assert row["last_latency"] == 0.7
