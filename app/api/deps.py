"""What the routes receive from FastAPI."""

from typing import Annotated

from fastapi import Depends, Request

from app.services import Services

from .errors import TooManyRequests


def _services(request: Request) -> Services:
    return request.app.state.services


def _limit(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    if seconds := request.app.state.limiter.wait(client):
        raise TooManyRequests(seconds)


App = Annotated[Services, Depends(_services)]
limited = Depends(_limit)
