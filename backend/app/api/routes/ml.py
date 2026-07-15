"""ML endpoints: anomalies (4.1) and cost forecast (4.2)."""

from __future__ import annotations

import duckdb
from fastapi import APIRouter, Depends, Query

from app.api.deps import get_connection
from app.api.schemas import AnomalyRow

router = APIRouter(prefix="/ml", tags=["ml"])


def _table_exists(con: duckdb.DuckDBPyConnection, name: str) -> bool:
    row = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?", [name]
    ).fetchone()
    return bool(row and row[0])


@router.get("/anomalies", response_model=list[AnomalyRow])
def anomalies(
    limit: int = Query(20, ge=1, le=200),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[AnomalyRow]:
    """Top flagged user-days. Empty until detection has been run (writes the table)."""
    if not _table_exists(con, "anomalies"):
        return []
    rows = con.execute(
        "SELECT user_email, day, cost, requests, error_count, off_hours_share, score, reason "
        "FROM anomalies WHERE is_anomaly ORDER BY score DESC LIMIT ?",
        [limit],
    ).fetchall()
    return [
        AnomalyRow(
            user_email=str(r[0]), day=r[1], cost=float(r[2]), requests=int(r[3]),
            error_count=int(r[4]), off_hours_share=float(r[5]), score=float(r[6]), reason=str(r[7]),
        )
        for r in rows
    ]
