"""Server-Sent Events endpoint broadcasting live aggregates (roadmap step 5.2)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.streaming.consumer import LiveStats

router = APIRouter(tags=["stream"])

_DISABLED: dict[str, object] = {
    "events_per_min": 0, "events_total": 0, "cost_today": 0.0,
    "last_model": None, "last_event_ts": None, "last_anomaly": None,
    "model_mix": {}, "streaming": False,
}


def build_payload(live: LiveStats | None, enabled: bool) -> dict[str, object]:
    """The SSE payload. `streaming` is true only when the consumer is actually
    running (STREAM_ENABLED=1), so a batch-mode API reports the disabled state
    instead of a misleading live-but-empty snapshot."""
    return {**live.snapshot(), "streaming": True} if (enabled and live) else dict(_DISABLED)


@router.get("/stream")
async def stream(request: Request) -> StreamingResponse:
    """Emit the rolling live stats every 2s as SSE (`text/event-stream`)."""
    live: LiveStats | None = getattr(request.app.state, "live_stats", None)
    enabled = bool(getattr(request.app.state, "stream_enabled", False))

    async def gen() -> AsyncIterator[str]:
        # The server cancels this generator when the client disconnects; no need
        # to poll is_disconnected() (which can deadlock before the first yield).
        while True:
            yield f"data: {json.dumps(build_payload(live, enabled))}\n\n"
            await asyncio.sleep(2.0)

    return StreamingResponse(gen(), media_type="text/event-stream")
