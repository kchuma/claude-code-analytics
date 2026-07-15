"""JSONL → Redpanda replayer (roadmap step 5.1).

Reads the telemetry file, flattens it to layer-3 events (reusing the shared
parser), and publishes one Kafka message per event to `telemetry.events`, keyed by
`logEvents[].id` and carrying that id as `_id` (skill Section 9). Playback is
time-compressed via `REPLAY_SPEED` (wall-clock seconds per simulated day) so a
60-day file streams in a couple of minutes. The consumer dedups on `_id`, so a
re-run (resume) never double-counts; `--skip` fast-forwards past already-sent
events.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from collections.abc import Iterable, Iterator
from datetime import datetime
from pathlib import Path

from app.config import get_settings
from app.ingest.models import Json
from app.ingest.parser import IngestStats, iter_events_from_batch_line

logger = logging.getLogger(__name__)

_TS_FMT = "%Y-%m-%dT%H:%M:%S.%fZ"


def iter_stream_messages(lines: Iterable[str]) -> Iterator[tuple[str, Json, str]]:
    """Yield (key, event-with-_id, event_timestamp) for every parsable event."""
    stats = IngestStats()
    for line in lines:
        for log_event_id, event in iter_events_from_batch_line(line, stats):
            ts = str(event.get("attributes", {}).get("event.timestamp", ""))
            yield log_event_id, {**event, "_id": log_event_id}, ts


def compute_wall_delay(
    prev_ts: str | None, cur_ts: str, replay_speed: float, *, max_sleep: float = 1.0
) -> float:
    """Wall-clock seconds to wait before emitting the next event.

    Maps simulated time to wall time (`replay_speed` seconds per simulated day),
    clamped to `[0, max_sleep]` so long idle gaps don't stall the stream.
    """
    if not prev_ts or not cur_ts or replay_speed <= 0:
        return 0.0
    try:
        delta = (datetime.strptime(cur_ts, _TS_FMT) - datetime.strptime(prev_ts, _TS_FMT))
    except ValueError:
        return 0.0
    sim_seconds = max(delta.total_seconds(), 0.0)
    wall = sim_seconds * (replay_speed / 86_400.0)
    return min(wall, max_sleep)


def run(
    file: str, bootstrap: str, topic: str, replay_speed: float,
    *, limit: int | None = None, skip: int = 0,
) -> int:
    """Publish events to Kafka. Returns the number published. Exits cleanly at EOF."""
    from confluent_kafka import Producer

    producer = Producer({"bootstrap.servers": bootstrap, "linger.ms": 50})
    published = 0
    prev_ts: str | None = None

    with open(file) as handle:
        for index, (key, value, ts) in enumerate(iter_stream_messages(handle)):
            if index < skip:
                prev_ts = ts
                continue
            delay = compute_wall_delay(prev_ts, ts, replay_speed)
            prev_ts = ts
            if delay > 0:
                time.sleep(delay)
            producer.produce(topic, key=key.encode(), value=json.dumps(value).encode())
            producer.poll(0)
            published += 1
            if published % 2000 == 0:
                producer.flush(5)
                logger.info("published %d events", published)
            if limit is not None and published >= limit:
                break

    producer.flush(10)
    logger.info("replay finished: %d events published to %s", published, topic)
    return published


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Replay telemetry JSONL into Redpanda")
    parser.add_argument("--file", default=f"{settings.data_dir}/telemetry_logs.jsonl")
    parser.add_argument("--bootstrap", default=settings.kafka_bootstrap)
    parser.add_argument("--topic", default=settings.kafka_topic)
    parser.add_argument("--speed", type=float, default=settings.replay_speed)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--skip", type=int, default=0)
    args = parser.parse_args()

    # Fall back to the bundled sample if the configured file is absent.
    file = args.file
    samples = ("data/sample/telemetry_logs.jsonl", "/app/data/sample/telemetry_logs.jsonl")
    if not Path(file).exists():
        for candidate in samples:
            if Path(candidate).exists():
                logger.warning("file %s not found; using bundled sample %s", args.file, candidate)
                file = candidate
                break

    run(file, args.bootstrap, args.topic, args.speed, limit=args.limit, skip=args.skip)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
