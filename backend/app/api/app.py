"""FastAPI application factory.

Opens ONE DuckDB connection for the process lifetime (single-writer model,
ADR-0001) and stores it on `app.state.db`; requests get per-request cursors via
the `get_connection` dependency. All routes live under `/api/v1`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_error_handlers
from app.api.routes import devex, finops, forecast, manager, meta, metrics, ml, stats
from app.config import get_settings
from app.db import connect

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    con = connect(get_settings().duckdb_path, read_only=True)
    app.state.db = con
    try:
        yield
    finally:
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
    return app
