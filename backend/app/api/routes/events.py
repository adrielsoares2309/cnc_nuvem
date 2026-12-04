from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.dependencies.auth import get_current_user
from app.core.realtime import realtime_broker
from app.models.usuario import Usuario

router = APIRouter(prefix="/events", tags=["Tempo Real (SSE)"])


@router.get("/stream")
async def stream_events(
    _current_user: Usuario = Depends(get_current_user),
) -> StreamingResponse:
    return StreamingResponse(
        realtime_broker.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
