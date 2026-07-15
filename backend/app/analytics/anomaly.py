"""Per-user-day anomaly detection (roadmap step 4.1).

Features per (user, day): total cost, request count, error count, and off-hours
share. Two detectors are combined (ADR-0006): scikit-learn IsolationForest (fixed
`random_state` for determinism) plus a robust median/MAD z-score fallback that
catches obvious univariate spikes even when they are rare. Results are persisted
to an `anomalies` table that the API reads.
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

FEATURES = ["cost", "requests", "error_count", "off_hours_share"]
RANDOM_STATE = 42
Z_THRESHOLD = 3.5

_FEATURE_SQL = """
WITH req AS (
  SELECT user_email, date_trunc('day', ts)::DATE AS day,
         COUNT(*) AS requests, SUM(cost_usd) AS cost,
         AVG(CASE WHEN hour(ts) BETWEEN 9 AND 17 THEN 0.0 ELSE 1.0 END) AS off_hours_share
  FROM api_requests GROUP BY 1, 2
),
err AS (
  SELECT user_email, date_trunc('day', ts)::DATE AS day, COUNT(*) AS error_count
  FROM api_errors GROUP BY 1, 2
)
SELECT r.user_email, r.day, r.cost, r.requests,
       COALESCE(e.error_count, 0) AS error_count, r.off_hours_share
FROM req r LEFT JOIN err e ON e.user_email = r.user_email AND e.day = r.day
"""

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS anomalies (
  user_email TEXT, day DATE, cost DOUBLE, requests BIGINT, error_count BIGINT,
  off_hours_share DOUBLE, score DOUBLE, is_anomaly BOOLEAN, reason TEXT
)
"""


def build_features(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """One row per active user-day with the four anomaly features."""
    return con.execute(_FEATURE_SQL).df()


def _robust_z(matrix: np.ndarray) -> np.ndarray:
    """Median/MAD z-scores per column; falls back to std when MAD is 0."""
    median = np.median(matrix, axis=0)
    mad = np.median(np.abs(matrix - median), axis=0)
    scale = np.where(mad > 0, mad / 0.6745, matrix.std(axis=0) + 1e-9)
    z: np.ndarray = (matrix - median) / scale
    return z


def _fmt(feature: str, value: float) -> str:
    if feature == "cost":
        return f"${value:.2f}"
    if feature == "off_hours_share":
        return f"{value * 100:.0f}% off-hours"
    return f"{int(round(value))}"


def _reason(row: pd.Series, zrow: np.ndarray) -> str:
    order = np.argsort(-np.abs(zrow))
    parts = []
    for idx in order[:2]:
        z = float(zrow[idx])
        if abs(z) < 2.0:
            continue
        feature = FEATURES[idx]
        parts.append(f"{feature} {_fmt(feature, float(row[feature]))} ({z:+.1f}σ)")
    return "; ".join(parts) if parts else "multivariate isolation-forest outlier"


def detect(df: pd.DataFrame, *, contamination: float = 0.02) -> pd.DataFrame:
    """Score and flag anomalies. Deterministic for a fixed input."""
    result = df.copy()
    if len(result) == 0:
        for col in ("score", "is_anomaly", "reason"):
            result[col] = pd.Series(dtype="object")
        return result

    matrix = result[FEATURES].to_numpy(dtype=float)
    forest = IsolationForest(contamination=contamination, random_state=RANDOM_STATE)
    forest.fit(matrix)
    iso_score = -forest.score_samples(matrix)  # higher = more anomalous
    iso_flag = forest.predict(matrix) == -1

    z = _robust_z(matrix)
    z_flag = np.max(np.abs(z), axis=1) > Z_THRESHOLD

    result["score"] = iso_score
    result["is_anomaly"] = iso_flag | z_flag
    result["reason"] = [_reason(result.iloc[i], z[i]) for i in range(len(result))]
    return result.sort_values("score", ascending=False).reset_index(drop=True)


def run_detection(con: duckdb.DuckDBPyConnection) -> int:
    """Recompute anomalies and persist them. Returns the anomaly count."""
    scored = detect(build_features(con))
    con.execute(_CREATE_SQL)
    con.execute("DELETE FROM anomalies")
    if len(scored) > 0:
        frame = scored[
            ["user_email", "day", *FEATURES, "score", "is_anomaly", "reason"]
        ]
        con.register("anomaly_frame", frame)
        try:
            con.execute("INSERT INTO anomalies SELECT * FROM anomaly_frame")
        finally:
            con.unregister("anomaly_frame")
    row = con.execute("SELECT COUNT(*) FROM anomalies WHERE is_anomaly").fetchone()
    return int(row[0]) if row else 0


def main() -> int:
    import argparse

    from app.config import get_settings
    from app.db import connect

    parser = argparse.ArgumentParser(description="Detect per-user-day cost/usage anomalies")
    parser.add_argument("--db", default=get_settings().duckdb_path)
    args = parser.parse_args()

    con = connect(args.db)
    try:
        count = run_detection(con)
        print(f"Flagged {count} anomalous user-days.")
        rows = con.execute(
            "SELECT user_email, day, score, reason FROM anomalies "
            "WHERE is_anomaly ORDER BY score DESC LIMIT 5"
        ).fetchall()
        for user, day, score, reason in rows:
            print(f"  {day} {user:<28} score={score:.3f}  {reason}")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
