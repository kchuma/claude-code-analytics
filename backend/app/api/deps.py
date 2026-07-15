"""Shared FastAPI dependencies."""

from __future__ import annotations

import duckdb
from fastapi import Request


def get_connection(request: Request) -> duckdb.DuckDBPyConnection:
    """A per-request DuckDB cursor over the process's single connection.

    `.cursor()` gives each request an independent execution context sharing the
    one underlying database, keeping the single-writer model (ADR-0001) intact.
    Tests override this dependency with their own connection.
    """
    db: duckdb.DuckDBPyConnection = request.app.state.db
    return db.cursor()
