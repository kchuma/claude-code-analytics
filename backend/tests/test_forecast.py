"""Cost-forecast tests (roadmap step 4.2)."""

from __future__ import annotations

from datetime import datetime, timedelta

import duckdb

from app.analytics.forecast import backtest_mape, holt_winters_forecast, run_forecast
from app.ingest.schema import init_schema


def seasonal_series(weeks: int = 8) -> list[float]:
    """Weekday-high / weekend-low daily cost with a clear weekly cycle."""
    return [6.0 if dow < 5 else 2.0 for _w in range(weeks) for dow in range(7)]


def test_forecast_shape_and_band_ordering() -> None:
    fc, lo, hi = holt_winters_forecast(seasonal_series(), horizon=14)
    assert len(fc) == len(lo) == len(hi) == 14
    assert all(low <= point <= high for low, point, high in zip(lo, fc, hi, strict=True))


def test_forecast_captures_weekly_seasonality() -> None:
    fc, _, _ = holt_winters_forecast(seasonal_series(), horizon=14)
    assert max(fc) - min(fc) > 1.0  # weekday vs weekend spread survives


def test_backtest_mape_reasonable() -> None:
    mape = backtest_mape(seasonal_series())
    assert mape is not None
    assert 0.0 <= mape < 0.5


def test_short_series_fallback() -> None:
    fc, lo, hi = holt_winters_forecast([1.0, 2.0, 3.0], horizon=5)
    assert len(fc) == len(lo) == len(hi) == 5


def test_run_forecast_over_duckdb() -> None:
    con = duckdb.connect(":memory:")
    init_schema(con)
    start = datetime(2025, 12, 1, 10, 0, 0)
    rows = []
    for d in range(56):
        day = start + timedelta(days=d)
        cost = 6.0 if day.weekday() < 5 else 2.0
        rows.append((f"r{d}", day, f"s{d}", "u@x", cost))
    con.executemany(
        "INSERT INTO api_requests (log_event_id, ts, session_id, user_email, cost_usd, model, "
        "input_tokens) VALUES (?, ?, ?, ?, ?, 'm', 100)",
        rows,
    )
    history, forecast, mape = run_forecast(con)
    assert len(history) == 56
    assert len(forecast) == 14
    assert mape is not None
