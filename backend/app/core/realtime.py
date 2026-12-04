import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, AsyncIterator

logger = logging.getLogger(__name__)


class RealtimeBroker:
    """Thread-safe pub/sub broker bridging sync MQTT callbacks and async SSE clients."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def _enqueue_all(self, event_payload: dict[str, Any]) -> None:
        dead: list[asyncio.Queue[dict[str, Any]]] = []
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event_payload)
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                    queue.put_nowait(event_payload)
                except Exception:
                    dead.append(queue)
        for queue in dead:
            self._subscribers.discard(queue)

    def publish(self, event_type: str, data: dict[str, Any]) -> None:
        envelope = {
            "event": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }
        if self._loop is None or self._loop.is_closed():
            return
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None

        if running_loop is self._loop:
            self._enqueue_all(envelope)
        else:
            self._loop.call_soon_threadsafe(self._enqueue_all, envelope)

    async def subscribe(self) -> AsyncIterator[str]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        try:
            # Initial connection event
            connected_event = {
                "event": "system.connected",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": {"status": "connected"},
            }
            yield f"event: system.connected\ndata: {json.dumps(connected_event, default=str, ensure_ascii=False)}\n\n"
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=20.0)
                    event_name = message["event"]
                    serialized = json.dumps(message, default=str, ensure_ascii=False)
                    yield f"event: {event_name}\ndata: {serialized}\n\n"
                except asyncio.TimeoutError:
                    # Keep-alive SSE comment
                    yield ": keep-alive\n\n"
        finally:
            self._subscribers.discard(queue)


realtime_broker = RealtimeBroker()
