"""Persona endpoint tests (roadmap step 2.2): Manager, FinOps, DevEx.

Covers the funnel invariant (succeeded <= accepted <= decided for every tool) and
that percentile endpoints return p50/p90/p99, plus one assertion per endpoint.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from datetime import datetime

import duckdb
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.api.app import create_app
from app.api.deps import get_connection
from app.ingest.schema import init_schema

TS = datetime(2026, 1, 15, 10, 0, 0)  # a Thursday, in business hours


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    c = duckdb.connect(":memory:")
    init_schema(c)
    c.executemany(
        "INSERT INTO employees VALUES (?, ?, ?, ?, ?)",
        [
            ("a@example.com", "Alex", "Backend Engineering", "L5", "Poland"),
            ("b@example.com", "Sam", "Data Engineering", "L4", "Germany"),
        ],
    )
    c.executemany(
        "INSERT INTO api_requests (log_event_id, ts, session_id, user_email, model, cost_usd, "
        "duration_ms, input_tokens, output_tokens, cache_read_tokens, cache_creation_tokens, "
        "terminal_type, cli_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("r1", TS, "s1", "a@example.com", "m", 3.0, 100, 100, 10, 1000, 5, "vscode", "2.1.50"),
            ("r2", TS, "s1", "a@example.com", "m", 2.0, 100, 100, 10, 800, 5, "vscode", "2.1.50"),
            ("r3", TS, "s2", "b@example.com", "m", 1.0, 100, 100, 10, 200, 5, "pycharm", "2.1.39"),
        ],
    )
    c.executemany(
        "INSERT INTO api_errors (log_event_id, ts, session_id, user_email, model, error, "
        "status_code, attempt, duration_ms) "
        "VALUES (?, ?, 's1', 'a@example.com', 'm', 'x', ?, 1, 5)",
        [("e1", TS, "429"), ("e2", TS, "500"), ("e3", TS, "429")],
    )
    # Bash: 10 decided, 8 accept, 2 reject; Read: 5 decided all accept.
    decisions = (
        [(f"db{i}", "Bash", "accept", "config") for i in range(8)]
        + [(f"dbr{i}", "Bash", "reject", "user_reject") for i in range(2)]
        + [(f"dr{i}", "Read", "accept", "config") for i in range(5)]
    )
    c.executemany(
        "INSERT INTO tool_decisions (log_event_id, ts, session_id, user_email, tool_name, "
        "decision, source) VALUES (?, ?, 's1', 'a@example.com', ?, ?, ?)",
        [(lid, TS, tool, dec, src) for lid, tool, dec, src in decisions],
    )
    # Bash: 8 results, 7 success; Read: 5 results, all success.
    results = (
        [(f"rb{i}", "Bash", i >= 1, 100 + i) for i in range(8)]
        + [(f"rr{i}", "Read", True, 10 + i) for i in range(5)]
    )
    c.executemany(
        "INSERT INTO tool_results (log_event_id, ts, session_id, user_email, tool_name, success, "
        "duration_ms) VALUES (?, ?, 's1', 'a@example.com', ?, ?, ?)",
        [(lid, TS, tool, ok, dur) for lid, tool, ok, dur in results],
    )
    # sessions: s1 has 3 turns, s2 has 1, s3 has 5.
    prompts = (
        [(f"p1{i}", "s1", 100 + i) for i in range(3)]
        + [("p2", "s2", 500)]
        + [(f"p3{i}", "s3", 2000 + i) for i in range(5)]
    )
    c.executemany(
        "INSERT INTO user_prompts (log_event_id, ts, session_id, user_email, prompt_length) "
        "VALUES (?, ?, ?, 'a@example.com', ?)",
        [(lid, TS, sid, length) for lid, sid, length in prompts],
    )
    yield c
    c.close()


@pytest_asyncio.fixture
async def client(con: duckdb.DuckDBPyConnection) -> AsyncIterator[AsyncClient]:
    app = create_app()
    app.dependency_overrides[get_connection] = lambda: con
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


# --- Manager ---


async def test_adoption_by_practice(client: AsyncClient) -> None:
    data = (await client.get("/api/v1/manager/adoption", params={"by": "practice"})).json()
    groups = {r["group"]: r for r in data}
    assert set(groups) == {"Backend Engineering", "Data Engineering"}
    assert groups["Backend Engineering"]["users"] == 1
    assert groups["Backend Engineering"]["requests"] == 2


async def test_adoption_bad_dimension_422(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/manager/adoption", params={"by": "nope"})).status_code == 422


async def test_active_users_and_terminal_and_cli(client: AsyncClient) -> None:
    au = (await client.get("/api/v1/manager/active-users-over-time")).json()
    assert au[0]["active_users"] == 2
    term_rows = (await client.get("/api/v1/manager/terminal-share")).json()
    assert {r["terminal_type"] for r in term_rows} == {"vscode", "pycharm"}
    clis = (await client.get("/api/v1/manager/cli-version-share")).json()
    assert sum(r["requests"] for r in clis) == 3


async def test_sessions_per_user(client: AsyncClient) -> None:
    data = (await client.get("/api/v1/manager/sessions-per-user")).json()
    by_user = {r["user_email"]: r for r in data}
    assert by_user["a@example.com"]["sessions"] == 1
    assert by_user["a@example.com"]["requests"] == 2


# --- FinOps ---


async def test_cost_by_user_top_n(client: AsyncClient) -> None:
    data = (await client.get("/api/v1/finops/cost-by", params={"by": "user", "limit": 1})).json()
    assert len(data) == 1
    assert data[0]["group"] == "a@example.com"  # 5.0 > 1.0
    assert data[0]["cost_usd"] == pytest.approx(5.0)


async def test_effective_cost_matches_hand_sql(
    client: AsyncClient, con: duckdb.DuckDBPyConnection
) -> None:
    cr, inp = con.execute(
        "SELECT SUM(cache_read_tokens), SUM(input_tokens) FROM api_requests"
    ).fetchone()
    expected_share = cr / (cr + inp)
    body = (await client.get("/api/v1/finops/effective-cost")).json()
    assert body["cache_read_share"] == pytest.approx(expected_share)
    assert body["est_input_saved_pct"] == pytest.approx(0.9 * expected_share)


async def test_error_by_status(client: AsyncClient) -> None:
    data = {r["status_code"]: r["count"] for r in
            (await client.get("/api/v1/finops/error-by-status")).json()}
    assert data == {"429": 2, "500": 1}


# --- DevEx ---


async def test_tool_funnel_invariant(client: AsyncClient) -> None:
    data = (await client.get("/api/v1/devex/tool-funnel")).json()
    by_tool = {r["tool_name"]: r for r in data}
    assert by_tool["Bash"] == {"tool_name": "Bash", "decided": 10, "accepted": 8, "succeeded": 7}
    for r in data:  # Trap 3 invariant
        assert r["succeeded"] <= r["accepted"] <= r["decided"]


async def test_tool_success_percentiles(client: AsyncClient) -> None:
    data = {r["tool_name"]: r for r in (await client.get("/api/v1/devex/tool-success")).json()}
    bash = data["Bash"]
    assert bash["results"] == 8
    assert bash["success_rate"] == pytest.approx(7 / 8)
    assert bash["p50_ms"] <= bash["p90_ms"] <= bash["p99_ms"]


async def test_rejection_sources(client: AsyncClient) -> None:
    data = {r["source"]: r["count"] for r in
            (await client.get("/api/v1/devex/rejection-sources")).json()}
    assert data["user_reject"] == 2
    assert data["config"] == 13  # 8 Bash + 5 Read accepts


async def test_session_depth_percentiles(client: AsyncClient) -> None:
    body = (await client.get("/api/v1/devex/session-depth")).json()
    assert body["max"] == 5
    assert body["p50"] <= body["p90"] <= body["p99"]
    hist = {b["turns"]: b["sessions"] for b in body["histogram"]}
    assert hist == {1: 1, 3: 1, 5: 1}


async def test_prompt_length_percentiles(client: AsyncClient) -> None:
    body = (await client.get("/api/v1/devex/prompt-length")).json()
    assert body["count"] == 9
    assert body["p50"] <= body["p90"] <= body["p99"]
    assert body["min"] == 100


async def test_activity_heatmap(client: AsyncClient) -> None:
    data = (await client.get("/api/v1/devex/activity-heatmap")).json()
    assert sum(c["prompts"] for c in data) == 9  # all prompts accounted for
    assert all(0 <= c["dow"] <= 6 and 0 <= c["hour"] <= 23 for c in data)
