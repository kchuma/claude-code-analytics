"""Cost-forecast endpoint (roadmap step 4.2)."""

from __future__ import annotations

import duckdb
from fastapi import APIRouter, Depends

from app.analytics.forecast import HORIZON, run_forecast
from app.api.deps import get_connection
from app.api.schemas import CostForecast, ForecastPoint, HistoryPoint

router = APIRouter(prefix="/forecast", tags=["forecast"])


@router.get("/cost", response_model=CostForecast)
def cost_forecast(
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> CostForecast:
    """Daily-cost history plus a 14-day Holt-Winters forecast with a band + MAPE."""
    history, forecast, mape = run_forecast(con)
    return CostForecast(
        history=[HistoryPoint(day=d, cost=c) for d, c in history],
        forecast=[
            ForecastPoint(day=d, forecast=f, lower=lo, upper=hi)
            for d, f, lo, hi in forecast
        ],
        backtest_mape=mape,
        horizon=HORIZON,
    )
