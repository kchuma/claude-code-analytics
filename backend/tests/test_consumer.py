"""Consumer + SSE tests (roadmap step 5.2)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import duckdb
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.api.app import create_app
from app.api.routes.stream import build_payload
from app.ingest.loader import load_events, table_counts
from app.ingest.parser import IngestStats
from app.ingest.schema import init_schema
from app.streaming.consumer import LiveStats, handle_message


def message(log_id: str, body: str, extra: dict[str, str]) -> bytes:
    event = {
        "body": body,
        "attributes": {
            "event.timestamp": "2026-01-15T10:20:30.123Z",
            "session.id": "s", "user.id": "u", "user.email": "a@example.com",
            "terminal.type": "vscode", **extra,
        },
        "scope": {"name": "n", "version": "2.1.50"},
        "resource": {"os.type": "darwin", "user.email": ""},
        "_id": log_id,
    }
    return json.dumps(event).encode()


API_REQ = {
    "model": "claude-opus-4-6", "cost_usd": "0.10", "duration_ms": "100",
    "input_tokens": "10", "output_tokens": "20", "cache_read_tokens": "1000",
    "cache_creation_tokens": "50",
}


def test_handle_message_uses_id_as_key() -> None:
    record = handle_message(message("abc", "claude_code.api_request", API_REQ), IngestStats())
    assert record is not None
    assert record.log_event_id == "abc"
    assert record.table == "api_requests"


def test_handle_message_bad_json_is_counted() -> None:
    stats = IngestStats()
    assert handle_message(b"{not json", stats) is None
    assert stats.malformed_event_json == 1


def test_consumer_ingest_is_idempotent() -> None:
    """THE idempotency test: replaying the same messages leaves counts unchanged."""
    con = duckdb.connect(":memory:")
    init_schema(con)
    msgs = [message(f"e{i}", "claude_code.api_request", API_REQ) for i in range(50)]

    def ingest() -> None:
        stats = IngestStats()
        records = [r for m in msgs if (r := handle_message(m, stats)) is not None]
        load_events(con, records)

    ingest()
    first = table_counts(con)
    ingest()  # second pass — same log_event_ids
    assert table_counts(con) == first
    assert first["api_requests"] == 50


def test_live_stats_record_and_snapshot() -> None:
    stats = LiveStats()
    for i in range(3):
        rec = handle_message(message(f"e{i}", "claude_code.api_request", API_REQ), IngestStats())
        assert rec is not None
        stats.record(rec)
    snap = stats.snapshot()
    assert snap["events_total"] == 3
    assert snap["events_per_min"] == 3
    assert snap["cost_today"] > 0
    assert snap["last_model"] == "claude-opus-4-6"


def test_live_stats_resets_cost_on_new_day() -> None:
    stats = LiveStats()
    stats.today = "2026-01-14"
    stats.cost_today = 99.0
    rec = handle_message(message("x", "claude_code.api_request", API_REQ), IngestStats())
    assert rec is not None
    stats.record(rec)  # event is 2026-01-15 -> new day resets
    assert stats.snapshot()["cost_today"] < 99.0


def test_stream_payload_disabled_and_live() -> None:
    assert build_payload(None, False)["streaming"] is False
    stats = LiveStats()
    rec = handle_message(message("e1", "claude_code.api_request", API_REQ), IngestStats())
    assert rec is not None
    stats.record(rec)
    # disabled overrides even when stats exist (batch mode)
    assert build_payload(stats, False)["streaming"] is False
    live_payload = build_payload(stats, True)
    assert live_payload["streaming"] is True
    assert live_payload["events_total"] == 1


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def test_stream_route_registered(client: AsyncClient) -> None:
    paths = (await client.get("/openapi.json")).json()["paths"]
    assert "/api/v1/stream" in paths


def test_utc_import_used() -> None:
    assert datetime(2026, 1, 1, tzinfo=UTC).tzinfo is UTC
