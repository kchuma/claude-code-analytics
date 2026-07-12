"""DuckDB connection helper.

DuckDB enforces a single writer (ADR-0001): only one process may hold a
read-write connection to the database file. In batch mode that is the ingest
CLI; at serving time it is the FastAPI process (which also hosts the streaming
consumer). Never open a second writer from another process.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from app.config import get_settings


def connect(path: str | None = None, *, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB connection, creating the parent directory if needed."""
    db_path = path or get_settings().duckdb_path
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(db_path, read_only=read_only)
