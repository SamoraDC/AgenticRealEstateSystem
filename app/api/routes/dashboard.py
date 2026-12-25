"""Panel for whoever runs the system: the path of each message and the health of each model."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.data import RentCastSource

from ..deps import App
from ..schemas import ApiResponse

router = APIRouter(tags=["dashboard"])

_PAGE = Path(__file__).parent.parent / "dashboard.html"


@router.get("/dashboard", include_in_schema=False)
async def page() -> FileResponse:
    """Return the page, which asks for the numbers by itself."""
    return FileResponse(_PAGE, media_type="text/html")


@router.get("/api/dashboard")
async def numbers(app: App) -> ApiResponse[dict[str, Any]]:
    """Return the latest turns and the totals since the process started.

    Turns carry filters, decisions and sizes, never what was written by the customer.
    """
    chat = app.chat
    live = app.sources.get("real")
    return ApiResponse(
        data={
            "started_at": chat.traces.started_at.isoformat(),
            "conversations": chat.sessions.count(),
            "totals": chat.traces.totals(),
            "durations": chat.traces.durations(),
            "turns": chat.traces.latest(40),
            "models": chat.chain.board.snapshot(),
            "next_model": chat.chain.status()["next"],
            "rentcast": live.usage() if isinstance(live, RentCastSource) else None,
        }
    )
