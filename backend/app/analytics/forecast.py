"""Daily cost forecasting with weekly seasonality (roadmap step 4.2).

Holt-Winters (statsmodels `ExponentialSmoothing`, additive trend + additive
period-7 seasonality). The confidence band is a normal approximation from the
in-sample residual standard deviation (statsmodels' Holt-Winters does not emit
prediction intervals directly). A rolling backtest holds out the last 7 days and
reports MAPE so the forecast's accuracy is stated honestly.
"""

from __future__ import annotations

from datetime import date, timedelta

import duckdb
import numpy as np
from statsmodels.tsa.holtwinters import ExponentialSmoothing

PERIOD = 7
HORIZON = 14
Z = 1.96


def holt_winters_forecast(
    values: list[float], horizon: int = HORIZON, period: int = PERIOD, z: float = Z
) -> tuple[list[float], list[float], list[float]]:
    """Return (forecast, lower, upper) for `horizon` steps ahead."""
    y = np.asarray(values, dtype=float)
    if len(y) < 2 * period:  # too short for seasonality — flat mean fallback
        mean = float(y.mean()) if y.size else 0.0
        sd = float(y.std()) if y.size else 0.0
        return [mean] * horizon, [mean - z * sd] * horizon, [mean + z * sd] * horizon

    fit = ExponentialSmoothing(
        y, trend="add", seasonal="add", seasonal_periods=period,
        initialization_method="estimated",
    ).fit()
    forecast = np.asarray(fit.forecast(horizon), dtype=float)
    resid = np.asarray(fit.resid, dtype=float)
    sigma = float(np.std(resid[np.isfinite(resid)])) if resid.size else 0.0
    return forecast.tolist(), (forecast - z * sigma).tolist(), (forecast + z * sigma).tolist()


def backtest_mape(values: list[float], holdout: int = PERIOD, period: int = PERIOD) -> float | None:
    """MAPE from holding out the last `holdout` days. None if the series is too short."""
    y = np.asarray(values, dtype=float)
    if len(y) <= holdout + 2 * period:
        return None
    forecast, _, _ = holt_winters_forecast(y[:-holdout].tolist(), horizon=holdout, period=period)
    actual = y[-holdout:]
    predicted = np.asarray(forecast, dtype=float)
    mask = actual != 0
    if not mask.any():
        return None
    return float(np.mean(np.abs((actual[mask] - predicted[mask]) / actual[mask])))


def daily_cost_series(con: duckdb.DuckDBPyConnection) -> tuple[list[date], list[float]]:
    rows = con.execute(
        "SELECT date_trunc('day', ts)::DATE AS day, COALESCE(SUM(cost_usd), 0) "
        "FROM api_requests GROUP BY day ORDER BY day"
    ).fetchall()
    return [r[0] for r in rows], [float(r[1]) for r in rows]


def run_forecast(
    con: duckdb.DuckDBPyConnection, horizon: int = HORIZON
) -> tuple[list[tuple[date, float]], list[tuple[date, float, float, float]], float | None]:
    """(history, forecast rows, backtest MAPE)."""
    days, values = daily_cost_series(con)
    if not days:
        return [], [], None
    forecast, lower, upper = holt_winters_forecast(values, horizon=horizon)
    mape = backtest_mape(values)
    future = [days[-1] + timedelta(days=i + 1) for i in range(horizon)]
    history = list(zip(days, values, strict=True))
    forecast_rows = list(zip(future, forecast, lower, upper, strict=True))
    return history, forecast_rows, mape
