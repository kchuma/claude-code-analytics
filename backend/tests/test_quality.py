"""Tests for the data-quality report (roadmap step 1.3).

Mechanics are tested deterministically on tiny in-memory datasets; the reference
dataset (if the loaded DuckDB file is present) is asserted to pass every band.
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import duckdb
import pytest

from app.analytics.quality import HAIKU, Check, run_quality_report
from app.db import connect
from app.ingest.schema import init_schema

REF_DB = Path(__file__).resolve().parents[2] / "data" / "telemetry.duckdb"
IN_BOUNDS_TS = datetime(2026, 1, 15, 10, 0, 0)


def mem() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    init_schema(con)
    return con


def checks_by_name(con: duckdb.DuckDBPyConnection) -> dict[str, Check]:
    return {c.name: c for c in run_quality_report(con).checks}


def test_check_band_is_inclusive() -> None:
    assert Check("x", 0.5, 0.5, 1.0).passed
    assert Check("x", 1.0, 0.5, 1.0).passed
    assert not Check("x", 0.49, 0.5, 1.0).passed


def test_rejection_rate_value() -> None:
    con = mem()
    rows = [(str(i), "accept") for i in range(98)] + [(str(100 + i), "reject") for i in range(2)]
    con.executemany(
        "INSERT INTO tool_decisions (log_event_id, tool_name, decision) VALUES (?, 'Bash', ?)", rows
    )
    check = checks_by_name(con)["rejection_rate"]
    assert check.value == pytest.approx(0.02)
    assert check.passed


def test_tool_success_rates() -> None:
    con = mem()
    bash = [(str(i), "Bash", i >= 7) for i in range(100)]  # 93 True
    read = [(str(1000 + i), "Read", i >= 2) for i in range(100)]  # 98 True
    con.executemany(
        "INSERT INTO tool_results (log_event_id, tool_name, success) VALUES (?, ?, ?)", bash + read
    )
    checks = checks_by_name(con)
    assert checks["bash_success_rate"].value == pytest.approx(0.93)
    assert checks["read_success_rate"].value == pytest.approx(0.98)


def test_model_share_value() -> None:
    con = mem()
    rows = [(str(i), HAIKU) for i in range(39)] + [
        (str(1000 + i), "claude-opus-4-6") for i in range(61)
    ]
    con.executemany(
        "INSERT INTO api_requests (log_event_id, model, cost_usd) VALUES (?, ?, 1.0)", rows
    )
    assert checks_by_name(con)["model_share_haiku"].value == pytest.approx(0.39)


def test_business_hours_and_null_email() -> None:
    con = mem()
    # 8 sessions start in-hours (hour 10), 2 out-of-hours (hour 3).
    prompts = [
        (str(i), f"s{i}", datetime(2026, 1, 15, 10 if i < 8 else 3, 0, 0)) for i in range(10)
    ]
    con.executemany(
        "INSERT INTO user_prompts (log_event_id, session_id, ts) VALUES (?, ?, ?)", prompts
    )
    con.execute(
        "INSERT INTO api_requests (log_event_id, model, cost_usd, user_email) "
        "VALUES ('e1', 'm', 1.0, '')"  # empty email should be flagged
    )
    checks = checks_by_name(con)
    assert checks["business_hours_share"].value == pytest.approx(0.8)
    assert checks["null_user_email_count"].value == 1.0


def test_ts_within_bounds_flag() -> None:
    con = mem()
    con.execute(
        "INSERT INTO api_requests (log_event_id, model, cost_usd, ts) VALUES (?, 'm', 1.0, ?)",
        ["e1", IN_BOUNDS_TS],
    )
    assert checks_by_name(con)["ts_within_bounds"].value == 1.0

    con.execute(
        "INSERT INTO api_requests (log_event_id, model, cost_usd, ts) VALUES (?, 'm', 1.0, ?)",
        ["e2", datetime(2030, 1, 1)],  # out of the reference window
    )
    assert checks_by_name(con)["ts_within_bounds"].value == 0.0


@pytest.mark.skipif(not REF_DB.exists(), reason="reference DuckDB not loaded")
def test_reference_dataset_passes_all_bands() -> None:
    con = connect(str(REF_DB), read_only=True)
    try:
        start = time.perf_counter()
        report = run_quality_report(con)
        elapsed = time.perf_counter() - start
    finally:
        con.close()
    failed = [c.name for c in report.checks if not c.passed]
    assert not failed, f"checks outside band: {failed}"
    assert elapsed < 10.0, f"report took {elapsed:.2f}s (>10s)"
