"""Structured error handling — never leak stack traces to clients."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "detail": "An unexpected error occurred."},
    )


def register_error_handlers(app: FastAPI) -> None:
    # Request validation (e.g. a bad `from` date) already yields FastAPI's 422;
    # this only catches genuinely unexpected server-side failures.
    app.add_exception_handler(Exception, _unhandled)
