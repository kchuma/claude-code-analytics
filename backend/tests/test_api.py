"""API tests (roadmap step 2.1) via httpx AsyncClient over a small in-memory DB.

Two endpoint results are cross-checked against hand-run SQL on the same data,
and invalid date params are asserted to yield 422 (not 500).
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

OPUS = "claude-opus-4-6"
HAIKU = "claude-haiku-4-5-20251001"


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
        "duration_ms, input_tokens, output_tokens, cache_read_tokens, cache_creation_tokens) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("1", datetime(2026, 1, 1, 10), "s1", "a@example.com", OPUS, 0.10, 100, 10, 20, 1000, 50),  # noqa: E501
            ("2", datetime(2026, 1, 1, 11), "s1", "a@example.com", OPUS, 0.20, 100, 30, 40, 3000, 50),  # noqa: E501
            ("3", datetime(2026, 1, 2, 10), "s2", "b@example.com", HAIKU, 0.01, 50, 5, 5, 100, 5),
        ],
    )
    c.execute(
        "INSERT INTO api_errors (log_event_id, ts, session_id, user_email, model, error, "
        "status_code, attempt, duration_ms) VALUES ('e1', ?, 's1', 'a@example.com', ?, 'boom', "
        "'500', 1, 10)",
        [datetime(2026, 1, 1, 10), OPUS],
    )
    yield c
    c.close()


@pytest_asyncio.fixture
async def client(con: duckdb.DuckDBPyConnection) -> AsyncIterator[AsyncClient]:
    app = create_app()
    app.dependency_overrides[get_connection] = lambda: con
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


async def test_health(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_meta_totals(client: AsyncClient, con: duckdb.DuckDBPyConnection) -> None:
    resp = await client.get("/api/v1/meta")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_requests"] == 3
    assert body["total_errors"] == 1
    assert body["total_cost_usd"] == pytest.approx(0.31)
    assert body["distinct_users"] == 2
    assert body["distinct_sessions"] == 2
    assert body["models"] == [HAIKU, OPUS]
    assert body["practices"] == ["Backend Engineering", "Data Engineering"]


async def test_cost_by_model_matches_hand_sql(
    client: AsyncClient, con: duckdb.DuckDBPyConnection
) -> None:
    expected = con.execute(
        "SELECT a.model, COUNT(*), SUM(a.cost_usd) FROM api_requests a "
        "GROUP BY a.model ORDER BY SUM(a.cost_usd) DESC"
    ).fetchall()
    data = (await client.get("/api/v1/metrics/cost-by-model")).json()
    got = [(d["model"], d["requests"], round(d["cost_usd"], 6)) for d in data]
    assert got == [(m, c, round(s, 6)) for m, c, s in expected]


async def test_cache_efficiency_matches_hand_sql(
    client: AsyncClient, con: duckdb.DuckDBPyConnection
) -> None:
    # opus: cache_read 4000, input 40 -> 4000 / 4040
    expected = con.execute(
        "SELECT SUM(cache_read_tokens)::DOUBLE / NULLIF(SUM(cache_read_tokens + input_tokens), 0) "
        "FROM api_requests WHERE model = ?",
        [OPUS],
    ).fetchone()
    data = (await client.get("/api/v1/metrics/cache-efficiency")).json()
    opus = next(d for d in data if d["model"] == OPUS)
    assert opus["cache_read_share"] == pytest.approx(expected[0])


async def test_practice_filter_uses_employee_join(client: AsyncClient) -> None:
    data = (
        await client.get("/api/v1/metrics/cost-by-model", params={"practice": "Data Engineering"})
    ).json()
    assert [d["model"] for d in data] == [HAIKU]  # only b@example.com's rows


async def test_volume_over_time(client: AsyncClient) -> None:
    data = (await client.get("/api/v1/metrics/volume-over-time")).json()
    by_day = {d["day"]: d for d in data}
    assert by_day["2026-01-01"]["requests"] == 2
    assert by_day["2026-01-01"]["errors"] == 1
    assert by_day["2026-01-01"]["error_rate"] == pytest.approx(0.5)
    assert by_day["2026-01-02"]["requests"] == 1
    assert by_day["2026-01-02"]["errors"] == 0


async def test_invalid_date_returns_422(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/metrics/cost-by-model", params={"from": "not-a-date"})
    assert resp.status_code == 422


async def test_cors_header_present(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert resp.headers.get("access-control-allow-origin") in ("*", "http://localhost:5173")


async def test_openapi_lists_all_endpoints(client: AsyncClient) -> None:
    paths = (await client.get("/openapi.json")).json()["paths"]
    for path in (
        "/api/v1/health", "/api/v1/meta", "/api/v1/metrics/cost-by-model",
        "/api/v1/metrics/cost-over-time", "/api/v1/metrics/cache-efficiency",
        "/api/v1/metrics/volume-over-time",
    ):
        assert path in paths
