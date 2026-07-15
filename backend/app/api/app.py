"""FastAPI application factory.

Opens ONE DuckDB connection for the process lifetime (single-writer model,
ADR-0001) and stores it on `app.state.db`; requests get per-request cursors via
the `get_connection` dependency. All routes live under `/api/v1`.
"""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_error_handlers
from app.api.routes import devex, finops, forecast, manager, meta, metrics, ml, stats, stream
from app.config import get_settings
from app.db import connect
from app.ingest.schema import init_schema
from app.streaming.consumer import LiveStats, run_consumer

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    # Streaming mode makes the API the single writer (ADR-0001); otherwise it is
    # strictly read-only and any batch writer (the ingest CLI) owns the file.
    con = connect(settings.duckdb_path, read_only=not settings.stream_enabled)
    app.state.db = con
    app.state.live_stats = LiveStats()
    app.state.stream_enabled = settings.stream_enabled

    stop: threading.Event | None = None
    worker: threading.Thread | None = None
    if settings.stream_enabled:
        init_schema(con)  # ensure tables exist even without a prior batch ingest
        db_lock = threading.Lock()
        stop = threading.Event()
        worker = threading.Thread(
            target=run_consumer,
            args=(con, db_lock, app.state.live_stats),
            kwargs={
                "bootstrap": settings.kafka_bootstrap,
                "topic": settings.kafka_topic,
                "group_id": settings.kafka_group_id,
                "stop": stop,
            },
            daemon=True,
            name="kafka-consumer",
        )
        worker.start()

    try:
        yield
    finally:
        if stop is not None:
            stop.set()
        if worker is not None:
            worker.join(timeout=5)
        con.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Claude Code Usage Analytics API",
        version="0.1.0",
        lifespan=lifespan,
    )
    register_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origin_list(),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(meta.router, prefix=API_PREFIX)
    app.include_router(metrics.router, prefix=API_PREFIX)
    app.include_router(manager.router, prefix=API_PREFIX)
    app.include_router(finops.router, prefix=API_PREFIX)
    app.include_router(devex.router, prefix=API_PREFIX)
    app.include_router(stats.router, prefix=API_PREFIX)
    app.include_router(ml.router, prefix=API_PREFIX)
    app.include_router(forecast.router, prefix=API_PREFIX)
    app.include_router(stream.router, prefix=API_PREFIX)
    return app
