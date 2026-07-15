"""FinOps persona endpoints: cost attribution & cache savings (roadmap step 2.2)."""

from __future__ import annotations

from typing import Literal

import duckdb
from fastapi import APIRouter, Depends, Query

from app.api.deps import get_connection
from app.api.filters import Filters, get_filters, where_and_join
from app.api.schemas import CostByRow, EffectiveCost, ErrorByStatusRow

router = APIRouter(prefix="/finops", tags=["finops"])

# Assumed cache-read discount: a cached input token bills at ~10% of a fresh one.
CACHE_READ_DISCOUNT = 0.9

_DIM = {"practice": ("emp.practice", True), "level": ("emp.level", True),
        "user": ("a.user_email", False)}


@router.get("/cost-by", response_model=list[CostByRow])
def cost_by(
    by: Literal["practice", "level", "user"] = "practice",
    limit: int = Query(10, ge=1, le=100),
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[CostByRow]:
    col, needs_join = _DIM[by]
    join, where, params = where_and_join(
        filters, "a", has_model=True, need_employee_join=needs_join
    )
    rows = con.execute(
        f"SELECT {col}, COALESCE(SUM(a.cost_usd), 0), COUNT(*) "
        f"FROM api_requests a{join}{where} GROUP BY {col} ORDER BY 2 DESC LIMIT ?",
        [*params, limit],
    ).fetchall()
    return [CostByRow(group=str(r[0]), cost_usd=float(r[1]), requests=int(r[2])) for r in rows]


@router.get("/effective-cost", response_model=EffectiveCost)
def effective_cost(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> EffectiveCost:
    join, where, params = where_and_join(filters, "a", has_model=True)
    row = con.execute(
        f"SELECT COALESCE(SUM(a.cost_usd), 0), COALESCE(SUM(a.cache_read_tokens), 0), "
        f"COALESCE(SUM(a.input_tokens), 0) FROM api_requests a{join}{where}",
        params,
    ).fetchone()
    cost, cache_read, inp = (float(row[0]), int(row[1]), int(row[2])) if row else (0.0, 0, 0)
    denom = cache_read + inp
    share = cache_read / denom if denom else 0.0
    return EffectiveCost(
        effective_cost_usd=cost,
        cache_read_tokens=cache_read,
        input_tokens=inp,
        cache_read_share=share,
        est_input_saved_pct=CACHE_READ_DISCOUNT * share,
    )


@router.get("/error-by-status", response_model=list[ErrorByStatusRow])
def error_by_status(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[ErrorByStatusRow]:
    join, where, params = where_and_join(filters, "e", has_model=True)
    rows = con.execute(
        f"SELECT e.status_code, COUNT(*) FROM api_errors e{join}{where} "
        f"GROUP BY e.status_code ORDER BY 2 DESC",
        params,
    ).fetchall()
    return [ErrorByStatusRow(status_code=str(r[0]), count=int(r[1])) for r in rows]
