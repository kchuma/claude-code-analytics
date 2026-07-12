"""Idempotent DuckDB loader for parsed telemetry + the employee dimension.

Idempotency (Trap 8): every fact row is keyed on `log_event_id`. Instead of
row-by-row `ON CONFLICT` inserts (which were ~470 rows/s on the full file), rows
are buffered per table, materialized as a DataFrame, and inserted set-based with
an anti-join against the target — re-running a load, or replaying the Kafka topic
(step 5.2), never changes row counts. Buffers flush in chunks to bound memory on
the full ~450k-event file.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from datetime import UTC
from typing import Any

import duckdb
import pandas as pd

from app.ingest.models import ParsedEvent
from app.ingest.schema import FACT_TABLES

# Column order per fact table — must match the DDL and the model field names.
_BASE = [
    "log_event_id", "ts", "session_id", "user_email", "user_id",
    "terminal_type", "cli_version", "os_type",
]
COLUMNS: dict[str, list[str]] = {
    "api_requests": [*_BASE, "model", "cost_usd", "duration_ms", "input_tokens",
                     "output_tokens", "cache_read_tokens", "cache_creation_tokens"],
    "api_errors": [*_BASE, "model", "error", "status_code", "attempt", "duration_ms"],
    "tool_decisions": [*_BASE, "tool_name", "decision", "source"],
    "tool_results": [*_BASE, "tool_name", "success", "duration_ms", "result_size_bytes"],
    "user_prompts": [*_BASE, "prompt_length"],
}

# Nullable BIGINT columns need pandas' nullable Int64 so missing values become
# SQL NULL (not NaN, which would fail the BIGINT cast).
_NULLABLE_INT = {"result_size_bytes"}


def _record_dict(record: ParsedEvent) -> dict[str, Any]:
    """Model as a dict with the timestamp normalized to naive UTC (schema is TIMESTAMP)."""
    data = record.model_dump()
    data["ts"] = data["ts"].astimezone(UTC).replace(tzinfo=None)
    return data


def _insert_frame(con: duckdb.DuckDBPyConnection, table: str, rows: list[dict[str, Any]]) -> None:
    """Insert a buffer of rows into `table`, skipping log_event_ids already present."""
    if not rows:
        return
    frame = pd.DataFrame(rows, columns=COLUMNS[table]).drop_duplicates("log_event_id")
    for col in _NULLABLE_INT & set(frame.columns):
        frame[col] = frame[col].astype("Int64")
    con.register("staging_frame", frame)
    try:
        con.execute(
            f"INSERT INTO {table} SELECT * FROM staging_frame s "
            f"WHERE NOT EXISTS (SELECT 1 FROM {table} t WHERE t.log_event_id = s.log_event_id)"
        )
    finally:
        con.unregister("staging_frame")


def load_events(
    con: duckdb.DuckDBPyConnection,
    records: Iterable[ParsedEvent],
    *,
    chunk_size: int = 50_000,
) -> int:
    """Insert parsed events idempotently. Returns the number of rows attempted."""
    buffers: dict[str, list[dict[str, Any]]] = {t: [] for t in FACT_TABLES}
    attempted = 0

    for record in records:
        buffers[record.table].append(_record_dict(record))
        attempted += 1
        if len(buffers[record.table]) >= chunk_size:
            _insert_frame(con, record.table, buffers[record.table])
            buffers[record.table].clear()

    for table in FACT_TABLES:
        _insert_frame(con, table, buffers[table])
        buffers[table].clear()
    return attempted


def load_employees(con: duckdb.DuckDBPyConnection, csv_path: str) -> int:
    """Load the employee dimension idempotently (keyed on email). Returns rows read."""
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        rows = [
            (r["email"], r["full_name"], r["practice"], r["level"], r["location"])
            for r in reader
        ]
    con.executemany(
        "INSERT INTO employees (email, full_name, practice, level, location) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT (email) DO NOTHING",
        rows,
    )
    return len(rows)


def table_counts(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Current row count for every fact table plus employees."""
    counts: dict[str, int] = {}
    for table in (*FACT_TABLES, "employees"):
        result = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        counts[table] = int(result[0]) if result else 0
    return counts


def total_cost(con: duckdb.DuckDBPyConnection) -> float:
    """SUM(cost_usd) across api_requests (matches the generator's total)."""
    result = con.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM api_requests").fetchone()
    return float(result[0]) if result else 0.0
