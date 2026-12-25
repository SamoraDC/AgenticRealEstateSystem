"""Turns every failure into the same JSON shape, with the right status code."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.data import DataSourceUnavailable, UnsupportedSearch, VisitProblem
from app.orchestration.service import ListingNotFound, SessionNotFound

from .schemas import ApiResponse

logger = logging.getLogger(__name__)


class TooManyRequests(Exception):
    """The client must wait before trying again."""

    def __init__(self, seconds: float) -> None:
        super().__init__("Too many messages in a short time. Wait a moment and try again.")
        self.seconds = seconds


def _answer(
    status: int, code: str, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    body = ApiResponse[None](success=False, error=message, code=code)
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


def _readable(error: RequestValidationError) -> str:
    parts = []
    for item in error.errors():
        place = [str(step) for step in item["loc"] if step not in ("body", "query", "path")]
        text = item["msg"].removeprefix("Value error, ")
        parts.append(f"{'.'.join(place)}: {text}" if place else text)
    return "; ".join(parts)


def install_error_handlers(app: FastAPI) -> None:
    """Register one handler for each kind of failure."""

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        return _answer(422, "invalid", _readable(error))

    @app.exception_handler(SessionNotFound)
    async def no_session(_: Request, __: SessionNotFound) -> JSONResponse:
        return _answer(404, "session_not_found", "This conversation does not exist or expired.")

    @app.exception_handler(ListingNotFound)
    async def no_listing(_: Request, __: ListingNotFound) -> JSONResponse:
        return _answer(404, "listing_not_found", "This listing does not exist.")

    @app.exception_handler(VisitProblem)
    async def no_visit(_: Request, error: VisitProblem) -> JSONResponse:
        return _answer(409 if error.code == "taken" else 422, error.code, str(error))

    @app.exception_handler(DataSourceUnavailable)
    async def no_source(_: Request, error: DataSourceUnavailable) -> JSONResponse:
        return _answer(503, "source_unavailable", str(error))

    @app.exception_handler(UnsupportedSearch)
    async def no_search(_: Request, error: UnsupportedSearch) -> JSONResponse:
        return _answer(422, "unsupported_search", str(error))

    @app.exception_handler(TooManyRequests)
    async def too_many(_: Request, error: TooManyRequests) -> JSONResponse:
        headers = {"Retry-After": str(max(1, round(error.seconds)))}
        return _answer(429, "too_many_requests", str(error), headers)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException) -> JSONResponse:
        code = "not_found" if error.status_code == 404 else "http_error"
        return _answer(error.status_code, code, str(error.detail), dict(error.headers or {}))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.error("%s %s failed", request.method, request.url.path, exc_info=error)
        return _answer(500, "internal", "Something went wrong here. Try again in a moment.")
