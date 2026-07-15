"""Advanced-statistics tests (roadmap step 2.3): pure helpers + endpoints."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from datetime import date, datetime

import duckdb
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.analytics.stats import histogram, mean_ci, spearman, weekly_decompose
from app.api.app import create_app
from app.api.deps import get_connection
from app.ingest.schema import init_schema

CORR_DAY = datetime(2026, 1, 5, 12, 0, 0)


# --- pure helpers -------------------------------------------------------------


def test_histogram_bins_sum_to_count() -> None:
    bins = histogram([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], nbins=5)
    assert len(bins) == 5
    assert sum(c for _, _, c in bins) == 10
    assert all(lo <= hi for lo, hi, _ in bins)


def test_histogram_empty_and_constant() -> None:
    assert histogram([], nbins=5) == []
    assert histogram([3, 3, 3], nbins=5) == []


def test_spearman_monotonic() -> None:
    coef, p = spearman([1, 2, 3, 4, 5], [10, 20, 30, 40, 50])
    assert coef == pytest.approx(1.0)
    assert p < 0.05


def test_mean_ci_brackets_mean() -> None:
    mean, lo, hi, n = mean_ci([2, 4, 6, 8, 10])
    assert mean == pytest.approx(6.0)
    assert lo < mean < hi
    assert n == 5


def test_weekly_decompose_shapes() -> None:
    result = weekly_decompose([float(x % 7) for x in range(28)])
    assert result is not None
    trend, seasonal, resid = result
    assert len(trend) == len(seasonal) == len(resid) == 28


def test_weekly_decompose_too_short() -> None:
    assert weekly_decompose([1.0, 2.0, 3.0]) is None


# --- endpoints ----------------------------------------------------------------


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    c = duckdb.connect(":memory:")
    init_schema(c)
    employees = [
        (f"u{i}@x", f"U{i}", "Backend Engineering" if i % 2 else "Data Engineering",
         f"L{i}", "Poland")
        for i in range(1, 7)
    ] + [("us@x", "US", "Backend Engineering", "L4", "Germany")]
    c.executemany("INSERT INTO employees VALUES (?, ?, ?, ?, ?)", employees)

    req = []
    # correlation/practice block: user i has i requests of cost 1.0 on CORR_DAY
    for i in range(1, 7):
        for j in range(i):
            req.append((f"c{i}_{j}", CORR_DAY, f"cs{i}", f"u{i}@x", 1.0))
    # seasonality block: 28 daily points with a weekday/weekend pattern
    for d in range(1, 29):
        day = datetime(2026, 2, d, 12, 0, 0)
        cost = 2.0 if day.weekday() >= 5 else 6.0
        req.append((f"s{d}", day, f"ss{d}", "us@x", cost))
    c.executemany(
        "INSERT INTO api_requests (log_event_id, ts, session_id, user_email, cost_usd, model, "
        "input_tokens) VALUES (?, ?, ?, ?, ?, 'm', 100)",
        req,
    )
    # prompts for the histogram
    c.executemany(
        "INSERT INTO user_prompts (log_event_id, ts, session_id, user_email, prompt_length) "
        "VALUES (?, ?, 'p', 'u1@x', ?)",
        [(f"p{k}", CORR_DAY, 10 + k * 5) for k in range(40)],
    )
    yield c
    c.close()


@pytest_asyncio.fixture
async def client(con: duckdb.DuckDBPyConnection) -> AsyncIterator[AsyncClient]:
    app = create_app()
    app.dependency_overrides[get_connection] = lambda: con
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def test_histogram_endpoint(client: AsyncClient) -> None:
    body = (await client.get(
        "/api/v1/stats/histogram", params={"metric": "prompt_length", "bins": 8}
    )).json()
    assert body["metric"] == "prompt_length"
    assert body["count"] == 40
    assert sum(b["count"] for b in body["bins"]) == 40


async def test_histogram_log_scale(client: AsyncClient) -> None:
    body = (await client.get(
        "/api/v1/stats/histogram", params={"metric": "prompt_length", "log": "true"}
    )).json()
    assert body["scale"] == "log"
    assert len(body["bins"]) > 0


async def test_correlation_returns_coef_and_pvalue(client: AsyncClient) -> None:
    body = (await client.get(
        "/api/v1/stats/correlation/level-usage",
        params={"metric": "cost", "from": "2026-01-05", "to": "2026-01-05"},
    )).json()
    assert body["n"] == 6
    assert body["coefficient"] == pytest.approx(1.0)  # cost == level, monotonic
    assert body["p_value"] < 0.05


async def test_practice_cost_comparison(client: AsyncClient) -> None:
    data = (await client.get(
        "/api/v1/stats/practice-cost-comparison",
        params={"from": "2026-01-05", "to": "2026-01-05"},
    )).json()
    assert len(data) == 2
    for row in data:
        assert row["ci_low"] <= row["mean_cost_per_user"] <= row["ci_high"]
        assert row["n_users"] >= 1


async def test_cost_seasonality(client: AsyncClient) -> None:
    data = (await client.get("/api/v1/stats/cost-seasonality")).json()
    assert len(data) >= 14
    assert any(p["seasonal"] is not None for p in data)
    assert all("observed" in p and isinstance(p["day"], str) for p in data)


def test_corr_day_is_a_date() -> None:
    assert isinstance(CORR_DAY.date(), date)
