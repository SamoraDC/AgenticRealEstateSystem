"""State of the application."""

from fastapi import APIRouter

from app.data import RentCastSource

from ..deps import App
from ..schemas import ApiResponse, Health, ModeStatus, RentCastUsage

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
async def health(app: App) -> ApiResponse[Health]:
    """Say which sources of listings and which models can be used now."""
    live = app.sources.get("real")
    usage = RentCastUsage(**live.usage()) if isinstance(live, RentCastSource) else None
    status = app.chat.chain.status()
    default = app.settings.data_mode
    return ApiResponse(
        data=Health(
            default_mode=default if default in app.sources else "mock",
            modes={
                "mock": ModeStatus(available=True, areas=list(app.sources["mock"].areas)),
                "real": ModeStatus(available=live is not None, usage=usage),
            },
            models=status["configured"],
            next_model=status["next"],
            dashboard=app.settings.dashboard_enabled,
        )
    )
