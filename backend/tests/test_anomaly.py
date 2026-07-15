"""Anomaly-detection tests (roadmap step 4.1)."""

from __future__ import annotations

from datetime import date, datetime

import duckdb
import numpy as np
import pandas as pd

from app.analytics.anomaly import FEATURES, detect, run_detection
from app.ingest.schema import init_schema


def normal_plus_spike() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    rows = [
        {
            "user_email": f"u{i % 5}",
            "day": date(2026, 1, 1 + i % 8),
            "cost": float(1 + rng.normal(0, 0.05)),
            "requests": 5,
            "error_count": 0,
            "off_hours_share": 0.1,
        }
        for i in range(40)
    ]
    rows.append({
        "user_email": "spike", "day": date(2026, 1, 9),
        "cost": 100.0, "requests": 80, "error_count": 30, "off_hours_share": 0.9,
    })
    return pd.DataFrame(rows)


def test_detect_is_deterministic() -> None:
    df = normal_plus_spike()
    a = detect(df)
    b = detect(df)
    assert np.allclose(a["score"].to_numpy(), b["score"].to_numpy())


def test_injected_spike_is_flagged() -> None:
    out = detect(normal_plus_spike())
    spike = out[out["user_email"] == "spike"].iloc[0]
    assert bool(spike["is_anomaly"]) is True
    assert "cost" in spike["reason"]


def test_detect_handles_empty() -> None:
    out = detect(pd.DataFrame(columns=["user_email", "day", *FEATURES]))
    assert len(out) == 0


def _con_with_data() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    init_schema(c)
    reqs = []
    n = 0
    for u in range(5):
        for d in range(1, 9):
            reqs.append((f"r{n}", datetime(2026, 1, d, 10), f"s{u}{d}", f"u{u}@x", 0.5, 100))
            n += 1
    reqs.append((f"r{n}", datetime(2026, 1, 9, 3), "sx", "spike@x", 80.0, 100))
    c.executemany(
        "INSERT INTO api_requests (log_event_id, ts, session_id, user_email, cost_usd, "
        "duration_ms, model, input_tokens) VALUES (?, ?, ?, ?, ?, ?, 'm', 100)",
        reqs,
    )
    c.execute(
        "INSERT INTO api_errors (log_event_id, ts, session_id, user_email, model, error, "
        "status_code, attempt, duration_ms) "
        "VALUES ('e1', ?, 'sx', 'spike@x', 'm', 'x', '500', 1, 5)",
        [datetime(2026, 1, 9, 3)],
    )
    return c


def test_run_detection_persists_and_is_stable() -> None:
    con = _con_with_data()
    count1 = run_detection(con)
    assert count1 >= 1
    top = con.execute(
        "SELECT user_email FROM anomalies WHERE is_anomaly ORDER BY score DESC LIMIT 1"
    ).fetchone()
    assert top is not None and top[0] == "spike@x"
    # re-running recomputes cleanly (DELETE + insert) with the same result
    assert run_detection(con) == count1
