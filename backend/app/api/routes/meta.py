"""Health and global metadata endpoints."""

from __future__ import annotations

import duckdb
from fastapi import APIRouter, Depends

from app.api.deps import get_connection
from app.api.schemas import Health, Meta

router = APIRouter()


@router.get("/health", response_model=Health, tags=["meta"])
def health() -> Health:
    return Health(status="ok")


def _column(con: duckdb.DuckDBPyConnection, sql: str) -> list[str]:
    return [str(row[0]) for row in con.execute(sql).fetchall() if row[0] is not None]


@router.get("/meta", response_model=Meta, tags=["meta"])
def meta(con: duckdb.DuckDBPyConnection = Depends(get_connection)) -> Meta:
    """Unfiltered overview: date range, headline totals, and filter options."""
    date_range = con.execute("SELECT MIN(ts)::DATE, MAX(ts)::DATE FROM api_requests").fetchone()
    totals = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(cost_usd), 0), "
        "COUNT(DISTINCT user_email), COUNT(DISTINCT session_id) FROM api_requests"
    ).fetchone()
    errors = con.execute("SELECT COUNT(*) FROM api_errors").fetchone()

    return Meta(
        date_from=date_range[0] if date_range else None,
        date_to=date_range[1] if date_range else None,
        total_requests=int(totals[0]) if totals else 0,
        total_cost_usd=float(totals[1]) if totals else 0.0,
        distinct_users=int(totals[2]) if totals else 0,
        distinct_sessions=int(totals[3]) if totals else 0,
        total_errors=int(errors[0]) if errors else 0,
        models=_column(con, "SELECT DISTINCT model FROM api_requests ORDER BY 1"),
        practices=_column(con, "SELECT DISTINCT practice FROM employees ORDER BY 1"),
        levels=_column(con, "SELECT DISTINCT level FROM employees ORDER BY 1"),
        locations=_column(con, "SELECT DISTINCT location FROM employees ORDER BY 1"),
    )
