"""Shared ingestion module: parse -> validate -> cast -> upsert.

One module, two entry points (batch CLI and streaming consumer) per ADR-0005.
The DuckDB loader/upsert lands in step 1.2; this step provides parsing,
validation, and the malformed-input policy.
"""

from app.ingest.models import (
    TABLE_FOR_BODY,
    ApiError,
    ApiRequest,
    ParsedEvent,
    ToolDecision,
    ToolResult,
    UserPrompt,
    build_record,
)
from app.ingest.parser import (
    IngestStats,
    iter_events_from_batch_line,
    parse_batch_lines,
    validate_event,
)

__all__ = [
    "ApiError",
    "ApiRequest",
    "IngestStats",
    "ParsedEvent",
    "TABLE_FOR_BODY",
    "ToolDecision",
    "ToolResult",
    "UserPrompt",
    "build_record",
    "iter_events_from_batch_line",
    "parse_batch_lines",
    "validate_event",
]
