"""In-process Kafka consumer + live aggregates (roadmap step 5.2).

Runs as a background thread inside the FastAPI process (single writer, ADR-0001):
it polls `telemetry.events`, parses each message with the SAME validate/cast path
as batch ingest (CLAUDE.md rule 5), and inserts idempotently via the shared
loader (dedup on `log_event_id`). It degrades gracefully — if the broker is down
it logs and retries with exponential backoff while the API keeps serving batch
data. `LiveStats` holds the rolling aggregates the SSE endpoint broadcasts.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import duckdb

from app.ingest.loader import load_events
from app.ingest.models import ApiRequest, Json, ParsedEvent
from app.ingest.parser import IngestStats, validate_event

logger = logging.getLogger(__name__)


def handle_message(value: bytes, stats: IngestStats) -> ParsedEvent | None:
    """Parse one Kafka message value (a layer-3 event carrying `_id`)."""
    try:
        event: Json = json.loads(value)
    except (ValueError, TypeError):
        stats.malformed_event_json += 1
        return None
    log_event_id = str(event.get("_id") or "")
    return validate_event(log_event_id, event, stats)


@dataclass
class LiveStats:
    """Thread-safe rolling aggregates for the live dashboard."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    arrivals: deque[float] = field(default_factory=lambda: deque(maxlen=10000))
    events_total: int = 0
    cost_today: float = 0.0
    today: str = ""
    last_model: str | None = None
    last_event_ts: str | None = None
    last_anomaly: str | None = None
    model_counts: dict[str, int] = field(default_factory=dict)

    def record(self, event: ParsedEvent) -> None:
        with self.lock:
            self.arrivals.append(time.monotonic())
            self.events_total += 1
            self.last_event_ts = event.ts.isoformat()
            day = event.ts.date().isoformat()
            if day != self.today:
                self.today = day
                self.cost_today = 0.0
            if isinstance(event, ApiRequest):
                self.cost_today += event.cost_usd
                self.last_model = event.model
                self.model_counts[event.model] = self.model_counts.get(event.model, 0) + 1
                if event.cost_usd > 0.5:  # lightweight live outlier flag
                    self.last_anomaly = f"{event.user_email}: ${event.cost_usd:.2f} ({event.model})"

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            now = time.monotonic()
            per_min = sum(1 for t in self.arrivals if now - t <= 60)
            return {
                "events_per_min": per_min,
                "events_total": self.events_total,
                "cost_today": round(self.cost_today, 4),
                "last_model": self.last_model,
                "last_event_ts": self.last_event_ts,
                "last_anomaly": self.last_anomaly,
                "model_mix": dict(self.model_counts),
            }


def run_consumer(
    con: duckdb.DuckDBPyConnection,
    db_lock: threading.Lock,
    stats: LiveStats,
    *,
    bootstrap: str,
    topic: str,
    group_id: str,
    stop: threading.Event,
    flush_interval: float = 1.0,
) -> None:
    """Consume until `stop` is set. Recreates the consumer with backoff on failure."""
    from confluent_kafka import Consumer

    backoff = 1.0
    while not stop.is_set():
        consumer = None
        try:
            consumer = Consumer({
                "bootstrap.servers": bootstrap,
                "group.id": group_id,
                "auto.offset.reset": "earliest",
                "enable.auto.commit": True,
            })
            consumer.subscribe([topic])
            backoff = 1.0
            buffer: list[ParsedEvent] = []
            istats = IngestStats()
            last_flush = time.monotonic()

            while not stop.is_set():
                msg = consumer.poll(0.5)
                if msg is not None and msg.error() is None:
                    value = msg.value()
                    record = handle_message(value, istats) if value is not None else None
                    if record is not None:
                        buffer.append(record)
                        stats.record(record)
                now = time.monotonic()
                if buffer and (len(buffer) >= 200 or now - last_flush >= flush_interval):
                    with db_lock:
                        load_events(con, buffer)
                    buffer.clear()
                    last_flush = now

            if buffer:
                with db_lock:
                    load_events(con, buffer)
        except Exception as exc:  # broker down / transient — degrade, don't crash
            logger.warning("consumer error (%s); retrying in %.1fs", exc, backoff)
            stop.wait(backoff)
            backoff = min(backoff * 2, 15.0)
        finally:
            if consumer is not None:
                try:
                    consumer.close()
                except Exception:  # noqa: BLE001 - close is best-effort
                    pass
