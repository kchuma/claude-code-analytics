"""Tests for the DuckDB schema + idempotent loader (roadmap step 1.2)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest

from app.ingest.loader import load_employees, load_events, table_counts, total_cost
from app.ingest.models import ApiRequest, ToolResult, UserPrompt
from app.ingest.schema import init_schema

UTC_TS = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def mem() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    init_schema(con)
    return con


def api_req(i: int, cost: float = 1.0) -> ApiRequest:
    return ApiRequest(
        log_event_id=str(i), ts=UTC_TS, session_id="s", user_email="a@example.com",
        user_id="u", terminal_type="vscode", cli_version="2.1", os_type="darwin",
        model="claude-opus-4-6", cost_usd=cost, duration_ms=1, input_tokens=1,
        output_tokens=1, cache_read_tokens=0, cache_creation_tokens=0,
    )


def tool_result(i: int) -> ToolResult:
    return ToolResult(
        log_event_id=str(i), ts=UTC_TS, session_id="s", user_email="a@example.com",
        user_id="u", tool_name="Bash", success=True, duration_ms=5,
    )


def user_prompt(i: int) -> UserPrompt:
    return UserPrompt(
        log_event_id=str(i), ts=UTC_TS, session_id="s", user_email="a@example.com",
        user_id="u", prompt_length=128,
    )


def test_init_schema_creates_all_tables() -> None:
    con = mem()
    tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    assert {
        "employees", "api_requests", "api_errors",
        "tool_decisions", "tool_results", "user_prompts",
    } <= tables


def test_load_is_idempotent() -> None:
    con = mem()
    records = [api_req(1), api_req(2), tool_result(3)]
    load_events(con, records)
    first = table_counts(con)
    load_events(con, records)  # second load — must not duplicate
    second = table_counts(con)
    assert first == second
    assert first["api_requests"] == 2
    assert first["tool_results"] == 1


def test_records_route_to_correct_tables() -> None:
    con = mem()
    load_events(con, [api_req(1), tool_result(2), user_prompt(3), api_req(4)])
    counts = table_counts(con)
    assert counts["api_requests"] == 2
    assert counts["tool_results"] == 1
    assert counts["user_prompts"] == 1
    assert counts["api_errors"] == 0


def test_total_cost_sums_api_requests() -> None:
    con = mem()
    load_events(con, [api_req(1, cost=0.01), api_req(2, cost=0.02), api_req(3, cost=0.03)])
    assert total_cost(con) == pytest.approx(0.06)


def test_timestamp_stored_as_naive_utc() -> None:
    con = mem()
    load_events(con, [api_req(1)])
    stored = con.execute("SELECT ts FROM api_requests").fetchone()
    assert stored is not None
    assert stored[0] == UTC_TS.replace(tzinfo=None)


def test_employees_load_idempotent(tmp_path: Path) -> None:
    csv_path = tmp_path / "employees.csv"
    csv_path.write_text(
        "email,full_name,practice,level,location\n"
        "a@example.com,Alex Chen,Backend Engineering,L5,Poland\n"
        "b@example.com,Sam Lee,Data Engineering,L4,Germany\n"
    )
    con = mem()
    assert load_employees(con, str(csv_path)) == 2
    load_employees(con, str(csv_path))  # second load — email PK dedups
    assert table_counts(con)["employees"] == 2

    # the dimension joins to telemetry on attributes email (Trap 2)
    load_events(con, [api_req(1)])
    row = con.execute(
        "SELECT e.practice FROM api_requests a JOIN employees e ON e.email = a.user_email"
    ).fetchone()
    assert row is not None and row[0] == "Backend Engineering"
