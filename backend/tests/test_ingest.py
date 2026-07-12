"""Tests for the shared ingestion parser/validator (roadmap step 1.1).

Covers: happy path per event type, string→number/bool casting, the literal
``"undefined"`` status code (Trap 4), missing optional ``tool_result_size_bytes``
(Trap 5), malformed JSON at both layers, unknown event types, and an end-to-end
corrupted 10-line sample proving the skip-count with zero crashes.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from app.ingest import (
    ApiError,
    ApiRequest,
    IngestStats,
    ToolDecision,
    ToolResult,
    UserPrompt,
    iter_events_from_batch_line,
    parse_batch_lines,
    validate_event,
)

Json = dict[str, Any]

# --- builders -----------------------------------------------------------------

SPECIFIC: dict[str, Json] = {
    "claude_code.api_request": {
        "model": "claude-opus-4-6",
        "cost_usd": "0.0712",
        "duration_ms": "10230",
        "input_tokens": "263",
        "output_tokens": "454",
        "cache_read_tokens": "73099",
        "cache_creation_tokens": "3149",
    },
    "claude_code.api_error": {
        "model": "claude-opus-4-6",
        "error": "Request was aborted.",
        "status_code": "429",
        "attempt": "2",
        "duration_ms": "500",
    },
    "claude_code.tool_decision": {
        "tool_name": "Bash",
        "decision": "accept",
        "source": "config",
    },
    "claude_code.tool_result": {
        "tool_name": "Bash",
        "success": "true",
        "duration_ms": "5169",
        "tool_result_size_bytes": "1234",
    },
    "claude_code.user_prompt": {
        "prompt": "<REDACTED>",
        "prompt_length": "128",
    },
}

MODEL_FOR_BODY = {
    "claude_code.api_request": ApiRequest,
    "claude_code.api_error": ApiError,
    "claude_code.tool_decision": ToolDecision,
    "claude_code.tool_result": ToolResult,
    "claude_code.user_prompt": UserPrompt,
}


def make_event(body: str, **overrides: Any) -> Json:
    """Build a valid raw layer-3 event; ``overrides`` patch the attributes."""
    attrs: Json = {
        "event.timestamp": "2026-01-15T10:20:30.123Z",
        "event.name": body.split(".", 1)[1],
        "session.id": "sess-1",
        "user.id": "uid-1",
        "user.email": "alex.chen@example.com",
        "user.account_uuid": "acc-1",
        "organization.id": "org-1",
        "terminal.type": "vscode",
        **SPECIFIC[body],
    }
    attrs.update(overrides)
    return {
        "body": body,
        "attributes": attrs,
        "scope": {"name": "com.anthropic.claude_code.events", "version": "2.1.50"},
        # resource email is always "" (Trap 2) — must be ignored in favor of attributes.
        "resource": {"os.type": "darwin", "user.email": ""},
    }


def batch_line(events: list[Json], bad_message_at: int | None = None) -> str:
    """Wrap layer-3 events into a JSONL batch line (layer 1)."""
    log_events = []
    for i, event in enumerate(events):
        message = "NOT JSON{" if i == bad_message_at else json.dumps(event)
        log_events.append({"id": str(10**55 + i), "timestamp": 1, "message": message})
    return json.dumps({"messageType": "DATA_MESSAGE", "logEvents": log_events})


# --- happy path ---------------------------------------------------------------


def test_each_event_type_parses_to_its_model() -> None:
    for body, model in MODEL_FOR_BODY.items():
        stats = IngestStats()
        record = validate_event("id-1", make_event(body), stats)
        assert record is not None
        assert isinstance(record, model)
        assert record.table == model.table
        assert stats.parsed == 1
        assert stats.skipped == 0


def test_common_fields_use_attributes_email_not_resource() -> None:
    # Trap 2: resource["user.email"] is "" — the real key is attributes["user.email"].
    record = validate_event("id-1", make_event("claude_code.api_request"), IngestStats())
    assert isinstance(record, ApiRequest)
    assert record.user_email == "alex.chen@example.com"
    assert record.cli_version == "2.1.50"
    assert record.os_type == "darwin"
    assert isinstance(record.ts, datetime)


# --- casting (Trap 1) ---------------------------------------------------------


def test_string_numeric_fields_are_cast() -> None:
    record = validate_event("id-1", make_event("claude_code.api_request"), IngestStats())
    assert isinstance(record, ApiRequest)
    assert record.cost_usd == 0.0712
    assert isinstance(record.cost_usd, float)
    assert record.duration_ms == 10230
    assert isinstance(record.duration_ms, int)
    assert record.cache_read_tokens == 73099


def test_success_string_is_cast_to_bool() -> None:
    yes = validate_event("a", make_event("claude_code.tool_result", success="true"), IngestStats())
    no = validate_event("b", make_event("claude_code.tool_result", success="false"), IngestStats())
    assert isinstance(yes, ToolResult) and yes.success is True
    assert isinstance(no, ToolResult) and no.success is False


# --- Trap 4: status_code may be "undefined" -----------------------------------


def test_undefined_status_code_stays_text() -> None:
    record = validate_event(
        "id-1", make_event("claude_code.api_error", status_code="undefined"), IngestStats()
    )
    assert isinstance(record, ApiError)
    assert record.status_code == "undefined"
    assert isinstance(record.status_code, str)


# --- Trap 5: optional tool_result_size_bytes ----------------------------------


def test_tool_result_size_bytes_is_optional() -> None:
    event = make_event("claude_code.tool_result")
    del event["attributes"]["tool_result_size_bytes"]
    without = validate_event("id-1", event, IngestStats())
    assert isinstance(without, ToolResult)
    assert without.result_size_bytes is None

    with_size = validate_event("id-2", make_event("claude_code.tool_result"), IngestStats())
    assert isinstance(with_size, ToolResult)
    assert with_size.result_size_bytes == 1234


# --- malformed input policy ---------------------------------------------------


def test_malformed_batch_line_is_counted_not_raised() -> None:
    stats = IngestStats()
    events = list(iter_events_from_batch_line("this is not json{", stats))
    assert events == []
    assert stats.malformed_batch_lines == 1
    assert stats.log_events == 0


def test_malformed_event_message_is_skipped() -> None:
    stats = IngestStats()
    line = batch_line([make_event("claude_code.api_request")] * 2, bad_message_at=0)
    events = list(iter_events_from_batch_line(line, stats))
    assert len(events) == 1  # one good event survives
    assert stats.malformed_event_json == 1


def test_unknown_event_type_is_skipped() -> None:
    stats = IngestStats()
    event = make_event("claude_code.api_request")
    event["body"] = "claude_code.mystery_event"
    assert validate_event("id-1", event, stats) is None
    assert stats.unknown_event_type == 1


def test_missing_required_field_is_validation_error() -> None:
    stats = IngestStats()
    event = make_event("claude_code.api_request")
    del event["attributes"]["cost_usd"]
    assert validate_event("id-1", event, stats) is None
    assert stats.validation_errors == 1


# --- acceptance: corrupted 10-line sample -------------------------------------


def test_corrupted_ten_line_sample_skip_counts() -> None:
    """10 lines mixing valid + every failure mode → exact counts, no crash."""
    unknown = make_event("claude_code.api_request")
    unknown["body"] = "claude_code.mystery_event"
    missing = make_event("claude_code.api_request")
    del missing["attributes"]["cost_usd"]

    lines = [
        batch_line([make_event("claude_code.api_request"), make_event("claude_code.tool_result")]),
        batch_line([make_event("claude_code.tool_decision")]),
        batch_line([make_event("claude_code.user_prompt"), make_event("claude_code.api_error")]),
        "this is not json{",  # malformed batch line
        batch_line([make_event("claude_code.api_request")] * 2, bad_message_at=1),  # 1 good, 1 bad
        batch_line([unknown]),  # unknown type
        batch_line([missing]),  # validation error
        batch_line([make_event("claude_code.tool_result")]),
        batch_line([make_event("claude_code.api_request")]),
        batch_line([make_event("claude_code.user_prompt")]),
    ]

    stats = IngestStats()
    records = list(parse_batch_lines(lines, stats))

    assert len(records) == 9
    assert stats.parsed == 9
    assert stats.malformed_batch_lines == 1
    assert stats.malformed_event_json == 1
    assert stats.unknown_event_type == 1
    assert stats.validation_errors == 1
    assert stats.skipped == 4
