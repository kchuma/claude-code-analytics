"""Three-layer telemetry parsing and the shared validation core.

Layer 1: each JSONL line is a batch. Layer 2: ``batch["logEvents"][].message`` is
a JSON-encoded STRING. Layer 3: parsing that string yields the telemetry event
(skill Section 1).

``validate_event`` is the transport-agnostic core (ADR-0005): both the batch CLI
and the Redpanda consumer feed it already-decoded layer-3 events. Malformed input
is never fatal — it is logged, counted, and skipped (CLAUDE.md rule 8).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from pydantic import ValidationError

from app.ingest.models import REGISTRY, Json, ParsedEvent, build_record

logger = logging.getLogger(__name__)


@dataclass
class IngestStats:
    """Counters for a run. ``skipped`` never causes a crash — it is reported."""

    batch_lines: int = 0
    malformed_batch_lines: int = 0
    log_events: int = 0
    malformed_event_json: int = 0
    unknown_event_type: int = 0
    validation_errors: int = 0
    parsed: int = 0
    parsed_by_type: dict[str, int] = field(default_factory=dict)

    @property
    def skipped(self) -> int:
        return (
            self.malformed_batch_lines
            + self.malformed_event_json
            + self.unknown_event_type
            + self.validation_errors
        )

    def summary(self) -> str:
        by_type = ", ".join(f"{k}={v}" for k, v in sorted(self.parsed_by_type.items()))
        return (
            f"parsed={self.parsed} skipped={self.skipped} "
            f"(malformed_batch={self.malformed_batch_lines}, "
            f"malformed_event_json={self.malformed_event_json}, "
            f"unknown_type={self.unknown_event_type}, "
            f"validation_errors={self.validation_errors}); by_type: {by_type}"
        )


def iter_events_from_batch_line(line: str, stats: IngestStats) -> Iterator[tuple[str, Json]]:
    """Parse one batch line (layers 1→2→3), yielding ``(log_event_id, event)``.

    A malformed batch line is counted and skipped whole; a log event whose
    ``message`` is not valid JSON is counted and skipped individually.
    """
    stats.batch_lines += 1
    try:
        batch = json.loads(line)
    except json.JSONDecodeError:
        stats.malformed_batch_lines += 1
        logger.debug("skipping malformed batch line")
        return

    for log_event in batch.get("logEvents", []):
        stats.log_events += 1
        log_event_id = str(log_event.get("id"))
        try:
            event = json.loads(log_event["message"])  # layers 2→3
        except (KeyError, TypeError, json.JSONDecodeError):
            stats.malformed_event_json += 1
            logger.debug("skipping log event %s: unparseable message", log_event_id)
            continue
        yield log_event_id, event


def validate_event(log_event_id: str, event: Json, stats: IngestStats) -> ParsedEvent | None:
    """Validate + cast one decoded layer-3 event. Shared by batch and stream.

    Returns the typed record, or ``None`` if the event is skipped (unknown type
    or failed validation). Never raises on bad data.
    """
    body = event.get("body")
    if body not in REGISTRY:
        stats.unknown_event_type += 1
        logger.debug("skipping event %s: unknown body %r", log_event_id, body)
        return None
    try:
        record = build_record(log_event_id, event)
    except (KeyError, ValidationError) as exc:
        stats.validation_errors += 1
        logger.debug("skipping event %s: validation error: %s", log_event_id, exc)
        return None
    stats.parsed += 1
    stats.parsed_by_type[body] = stats.parsed_by_type.get(body, 0) + 1
    return record


def parse_batch_lines(
    lines: Iterable[str], stats: IngestStats | None = None
) -> Iterator[ParsedEvent]:
    """Batch entrypoint: stream valid typed records from raw JSONL lines.

    Accumulates counts into ``stats`` (created if not supplied). Both parsing
    layers and validation share the same skip policy.
    """
    if stats is None:
        stats = IngestStats()
    for line in lines:
        for log_event_id, event in iter_events_from_batch_line(line, stats):
            record = validate_event(log_event_id, event, stats)
            if record is not None:
                yield record
