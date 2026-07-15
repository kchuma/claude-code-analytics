"""Advanced-statistics endpoints (roadmap step 2.3, optional enhancement)."""

from __future__ import annotations

from typing import Literal

import duckdb
from fastapi import APIRouter, Depends, Query

from app.analytics.stats import histogram, mean_ci, spearman, weekly_decompose
from app.api.deps import get_connection
from app.api.filters import Filters, get_filters, where_and_join
from app.api.schemas import (
    Histogram,
    HistogramBin,
    LevelCorrelation,
    PracticeCostRow,
    SeasonalityPoint,
)

router = APIRouter(prefix="/stats", tags=["stats"])

# metric -> (table, alias, column)
_HIST_METRIC = {
    "prompt_length": ("user_prompts", "u", "prompt_length"),
    "request_duration_ms": ("api_requests", "a", "duration_ms"),
    "input_tokens": ("api_requests", "a", "input_tokens"),
    "output_tokens": ("api_requests", "a", "output_tokens"),
    "cost_usd": ("api_requests", "a", "cost_usd"),
}
_USAGE_AGG = {
    "cost": "COALESCE(SUM(a.cost_usd), 0)",
    "requests": "COUNT(*)",
    "sessions": "COUNT(DISTINCT a.session_id)",
}


def _level_ordinal(level: str) -> int | None:
    """'L5' -> 5. Returns None for anything unparseable."""
    if level and level.startswith("L") and level[1:].isdigit():
        return int(level[1:])
    return None


@router.get("/histogram", response_model=Histogram)
def distribution_histogram(
    metric: Literal["prompt_length", "request_duration_ms", "input_tokens",
                    "output_tokens", "cost_usd"] = "prompt_length",
    bins: int = Query(30, ge=5, le=200),
    log: bool = False,
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> Histogram:
    table, alias, column = _HIST_METRIC[metric]
    has_model = table == "api_requests"
    join, where, params = where_and_join(filters, alias, has_model=has_model)
    values = con.execute(
        f"SELECT {alias}.{column}::DOUBLE AS v FROM {table} {alias}{join}{where}",
        params,
    ).fetchnumpy()["v"]
    hist = histogram(list(values), nbins=bins, log=log)
    return Histogram(
        metric=metric,
        scale="log" if log else "linear",
        count=int(len(values)),
        bins=[HistogramBin(lo=lo, hi=hi, count=c) for lo, hi, c in hist],
    )


@router.get("/correlation/level-usage", response_model=LevelCorrelation)
def level_usage_correlation(
    metric: Literal["cost", "requests", "sessions"] = "cost",
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> LevelCorrelation:
    """Spearman correlation between seniority level (L1..L10) and per-user usage."""
    join, where, params = where_and_join(filters, "a", has_model=True, need_employee_join=True)
    rows = con.execute(
        f"SELECT emp.level, {_USAGE_AGG[metric]} FROM api_requests a{join}{where} "
        f"GROUP BY a.user_email, emp.level",
        params,
    ).fetchall()
    pairs = [(_level_ordinal(str(lvl)), float(val)) for lvl, val in rows]
    xs = [float(lo) for lo, _ in pairs if lo is not None]
    ys = [val for lo, val in pairs if lo is not None]
    coef, p = spearman(xs, ys)
    return LevelCorrelation(
        metric=metric, coefficient=coef, p_value=p, n=len(xs),
        note="Spearman rank correlation of seniority level vs per-user " + metric,
    )


@router.get("/practice-cost-comparison", response_model=list[PracticeCostRow])
def practice_cost_comparison(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[PracticeCostRow]:
    """Per-practice mean cost per user with a 95% confidence interval."""
    join, where, params = where_and_join(filters, "a", has_model=True, need_employee_join=True)
    rows = con.execute(
        f"SELECT emp.practice, a.user_email, COALESCE(SUM(a.cost_usd), 0) "
        f"FROM api_requests a{join}{where} GROUP BY emp.practice, a.user_email",
        params,
    ).fetchall()
    samples: dict[str, list[float]] = {}
    for practice, _user, cost in rows:
        samples.setdefault(str(practice), []).append(float(cost))

    out: list[PracticeCostRow] = []
    for practice, costs in samples.items():
        mean, lo, hi, n = mean_ci(costs)
        out.append(PracticeCostRow(
            practice=practice, n_users=n, mean_cost_per_user=mean, ci_low=lo, ci_high=hi
        ))
    out.sort(key=lambda r: r.mean_cost_per_user, reverse=True)
    return out


@router.get("/cost-seasonality", response_model=list[SeasonalityPoint])
def cost_seasonality(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[SeasonalityPoint]:
    """Weekly (period=7) additive decomposition of the daily cost series."""
    join, where, params = where_and_join(filters, "a", has_model=True)
    rows = con.execute(
        f"SELECT date_trunc('day', a.ts)::DATE AS day, COALESCE(SUM(a.cost_usd), 0) "
        f"FROM api_requests a{join}{where} GROUP BY day ORDER BY day",
        params,
    ).fetchall()
    days = [r[0] for r in rows]
    observed = [float(r[1]) for r in rows]
    decomposed = weekly_decompose(observed)
    if decomposed is None:
        return [
            SeasonalityPoint(day=d, observed=o, trend=None, seasonal=None, resid=None)
            for d, o in zip(days, observed, strict=True)
        ]
    trend, seasonal, resid = decomposed
    return [
        SeasonalityPoint(day=d, observed=o, trend=t, seasonal=s, resid=r)
        for d, o, t, s, r in zip(days, observed, trend, seasonal, resid, strict=True)
    ]
