"""Conversations with the agents."""

from fastapi import APIRouter

from app.orchestration.service import ChatReply
from config.settings import DataMode

from ..deps import App, limited
from ..schemas import (
    AGENT_FOR_MODE,
    ApiResponse,
    ChatRequest,
    EndRequest,
    History,
    StartRequest,
)

router = APIRouter(prefix="/api/agent", tags=["agents"])


@router.post("/session/start", dependencies=[limited])
async def start(app: App, request: StartRequest, mode: DataMode = "mock") -> ApiResponse[ChatReply]:
    """Open a conversation. The welcome is written by the application and costs no quota."""
    return ApiResponse(
        data=await app.chat.start(
            mode=mode,
            language=request.language,
            agent=AGENT_FOR_MODE[request.agent_mode],
            property_id=request.property_id,
        )
    )


@router.post("/chat", dependencies=[limited])
async def chat(app: App, request: ChatRequest) -> ApiResponse[ChatReply]:
    """Answer a message, with the source of listings chosen when the conversation started."""
    return ApiResponse(
        data=await app.chat.chat(request.session_id, request.message, request.action)
    )


@router.get("/session/{session_id}/history")
async def history(app: App, session_id: str) -> ApiResponse[History]:
    """Return the messages of a conversation and what was on the screen when it stopped."""
    state, current = await app.chat.resume(session_id)
    return ApiResponse(
        data=History(
            session_id=session_id,
            language=state.language,
            messages=state.dialogue,
            current=current,
        )
    )


@router.post("/session/end")
async def end(app: App, request: EndRequest) -> ApiResponse[None]:
    """Forget a conversation."""
    app.chat.end(request.session_id)
    return ApiResponse()
