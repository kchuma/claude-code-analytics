"""Core metric endpoints shared by all dashboards (roadmap step 2.1)."""

from __future__ import annotations

import duckdb
from fastapi import APIRouter, Depends

from app.api.deps import get_connection
from app.api.filters import Filters, get_filters, where_and_join
from app.api.schemas import CacheEfficiency, CostPoint, ModelCost, VolumePoint

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/cost-by-model", response_model=list[ModelCost])
def cost_by_model(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[ModelCost]:
    join, where, params = where_and_join(filters, "a", has_model=True)
    rows = con.execute(
        f"SELECT a.model, COUNT(*), COALESCE(SUM(a.cost_usd), 0), "
        f"COALESCE(SUM(a.input_tokens), 0), COALESCE(SUM(a.output_tokens), 0), "
        f"COALESCE(SUM(a.cache_read_tokens), 0), COALESCE(SUM(a.cache_creation_tokens), 0) "
        f"FROM api_requests a{join}{where} "
        f"GROUP BY a.model ORDER BY SUM(a.cost_usd) DESC",
        params,
    ).fetchall()
    return [
        ModelCost(
            model=r[0], requests=int(r[1]), cost_usd=float(r[2]),
            input_tokens=int(r[3]), output_tokens=int(r[4]),
            cache_read_tokens=int(r[5]), cache_creation_tokens=int(r[6]),
        )
        for r in rows
    ]


@router.get("/cost-over-time", response_model=list[CostPoint])
def cost_over_time(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[CostPoint]:
    join, where, params = where_and_join(filters, "a", has_model=True)
    rows = con.execute(
        f"SELECT date_trunc('day', a.ts)::DATE AS day, COALESCE(SUM(a.cost_usd), 0), "
        f"COUNT(*), COALESCE(SUM(a.input_tokens), 0), COALESCE(SUM(a.output_tokens), 0) "
        f"FROM api_requests a{join}{where} GROUP BY day ORDER BY day",
        params,
    ).fetchall()
    return [
        CostPoint(
            day=r[0], cost_usd=float(r[1]), requests=int(r[2]),
            input_tokens=int(r[3]), output_tokens=int(r[4]),
        )
        for r in rows
    ]


@router.get("/cache-efficiency", response_model=list[CacheEfficiency])
def cache_efficiency(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[CacheEfficiency]:
    join, where, params = where_and_join(filters, "a", has_model=True)
    rows = con.execute(
        f"SELECT a.model, COALESCE(SUM(a.cache_read_tokens), 0), "
        f"COALESCE(SUM(a.input_tokens), 0), "
        f"SUM(a.cache_read_tokens)::DOUBLE "
        f"/ NULLIF(SUM(a.cache_read_tokens + a.input_tokens), 0) "
        f"FROM api_requests a{join}{where} GROUP BY a.model ORDER BY 4 DESC NULLS LAST",
        params,
    ).fetchall()
    return [
        CacheEfficiency(
            model=r[0], cache_read_tokens=int(r[1]), input_tokens=int(r[2]),
            cache_read_share=float(r[3]) if r[3] is not None else 0.0,
        )
        for r in rows
    ]


@router.get("/volume-over-time", response_model=list[VolumePoint])
def volume_over_time(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[VolumePoint]:
    req_join, req_where, req_params = where_and_join(filters, "a", has_model=True)
    err_join, err_where, err_params = where_and_join(filters, "e", has_model=True)

    requests = dict(
        con.execute(
            f"SELECT date_trunc('day', a.ts)::DATE AS day, COUNT(*) "
            f"FROM api_requests a{req_join}{req_where} GROUP BY day",
            req_params,
        ).fetchall()
    )
    errors = dict(
        con.execute(
            f"SELECT date_trunc('day', e.ts)::DATE AS day, COUNT(*) "
            f"FROM api_errors e{err_join}{err_where} GROUP BY day",
            err_params,
        ).fetchall()
    )

    points: list[VolumePoint] = []
    for day in sorted(set(requests) | set(errors)):
        n_req = int(requests.get(day, 0))
        n_err = int(errors.get(day, 0))
        points.append(
            VolumePoint(
                day=day, requests=n_req, errors=n_err,
                error_rate=(n_err / n_req) if n_req else 0.0,
            )
        )
    return points
