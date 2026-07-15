"""Manager persona endpoints: adoption & activity (roadmap step 2.2)."""

from __future__ import annotations

from typing import Literal

import duckdb
from fastapi import APIRouter, Depends

from app.api.deps import get_connection
from app.api.filters import Filters, get_filters, where_and_join
from app.api.schemas import (
    ActiveUsersPoint,
    AdoptionRow,
    CliVersionRow,
    SessionsPerUserRow,
    TerminalRow,
)

router = APIRouter(prefix="/manager", tags=["manager"])

_DIM_COLUMN = {"practice": "emp.practice", "level": "emp.level", "location": "emp.location"}


@router.get("/adoption", response_model=list[AdoptionRow])
def adoption(
    by: Literal["practice", "level", "location"] = "practice",
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[AdoptionRow]:
    col = _DIM_COLUMN[by]
    join, where, params = where_and_join(filters, "a", has_model=True, need_employee_join=True)
    rows = con.execute(
        f"SELECT {col}, COUNT(DISTINCT a.user_email), COUNT(*), COALESCE(SUM(a.cost_usd), 0) "
        f"FROM api_requests a{join}{where} GROUP BY {col} ORDER BY 4 DESC",
        params,
    ).fetchall()
    return [
        AdoptionRow(group=str(r[0]), users=int(r[1]), requests=int(r[2]), cost_usd=float(r[3]))
        for r in rows
    ]


@router.get("/active-users-over-time", response_model=list[ActiveUsersPoint])
def active_users_over_time(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[ActiveUsersPoint]:
    join, where, params = where_and_join(filters, "a", has_model=True)
    rows = con.execute(
        f"SELECT date_trunc('day', a.ts)::DATE AS day, COUNT(DISTINCT a.user_email) "
        f"FROM api_requests a{join}{where} GROUP BY day ORDER BY day",
        params,
    ).fetchall()
    return [ActiveUsersPoint(day=r[0], active_users=int(r[1])) for r in rows]


@router.get("/sessions-per-user", response_model=list[SessionsPerUserRow])
def sessions_per_user(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[SessionsPerUserRow]:
    join, where, params = where_and_join(filters, "a", has_model=True)
    rows = con.execute(
        f"SELECT a.user_email, COUNT(DISTINCT a.session_id), COUNT(*), "
        f"COALESCE(SUM(a.cost_usd), 0) "
        f"FROM api_requests a{join}{where} GROUP BY a.user_email ORDER BY 2 DESC",
        params,
    ).fetchall()
    return [
        SessionsPerUserRow(
            user_email=str(r[0]), sessions=int(r[1]), requests=int(r[2]), cost_usd=float(r[3])
        )
        for r in rows
    ]


@router.get("/terminal-share", response_model=list[TerminalRow])
def terminal_share(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[TerminalRow]:
    join, where, params = where_and_join(filters, "a", has_model=True)
    rows = con.execute(
        f"SELECT a.terminal_type, COUNT(DISTINCT a.user_email), COUNT(*) "
        f"FROM api_requests a{join}{where} GROUP BY a.terminal_type ORDER BY 3 DESC",
        params,
    ).fetchall()
    return [TerminalRow(terminal_type=str(r[0]), users=int(r[1]), requests=int(r[2])) for r in rows]


@router.get("/cli-version-share", response_model=list[CliVersionRow])
def cli_version_share(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[CliVersionRow]:
    join, where, params = where_and_join(filters, "a", has_model=True)
    rows = con.execute(
        f"SELECT a.cli_version, COUNT(*) FROM api_requests a{join}{where} "
        f"GROUP BY a.cli_version ORDER BY 2 DESC",
        params,
    ).fetchall()
    return [CliVersionRow(cli_version=str(r[0]), requests=int(r[1])) for r in rows]
