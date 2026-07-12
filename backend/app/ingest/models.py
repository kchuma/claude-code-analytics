"""Pydantic models for each telemetry event type, plus the raw-event → model
mapping used by the parser.

All numeric/boolean telemetry attributes arrive as STRINGS (skill Trap 1); the
models below rely on Pydantic v2's lax coercion to cast them to typed columns at
ingestion. Traps handled here:
  - Trap 1: string→number/bool casts (cost_usd, *_tokens, duration_ms, success).
  - Trap 2: the real email is ``attributes["user.email"]`` — NOT the resource one.
  - Trap 4: ``status_code`` may be the literal ``"undefined"`` → kept as ``str``.
  - Trap 5: ``tool_result_size_bytes`` is optional (~30%) → nullable.
The fields mirror the target DuckDB schema (skill Section 6) one-to-one.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, ClassVar

from pydantic import BaseModel

Json = dict[str, Any]


class _EventBase(BaseModel):
    """Columns shared by every fact table (skill Section 6)."""

    table: ClassVar[str]

    log_event_id: str
    ts: datetime
    session_id: str
    user_email: str
    user_id: str
    terminal_type: str | None = None
    cli_version: str | None = None
    os_type: str | None = None


class ApiRequest(_EventBase):
    table: ClassVar[str] = "api_requests"

    model: str
    cost_usd: float
    duration_ms: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_creation_tokens: int


class ApiError(_EventBase):
    table: ClassVar[str] = "api_errors"

    model: str
    error: str
    status_code: str  # Trap 4: may be "undefined" — keep as text.
    attempt: int
    duration_ms: int


class ToolDecision(_EventBase):
    table: ClassVar[str] = "tool_decisions"

    tool_name: str
    decision: str
    source: str


class ToolResult(_EventBase):
    table: ClassVar[str] = "tool_results"

    tool_name: str
    success: bool
    duration_ms: int
    result_size_bytes: int | None = None  # Trap 5: present in ~30% of events.


class UserPrompt(_EventBase):
    table: ClassVar[str] = "user_prompts"

    prompt_length: int


ParsedEvent = ApiRequest | ApiError | ToolDecision | ToolResult | UserPrompt


# --- raw attribute extraction per event type ----------------------------------
# Each function pulls the type-specific fields out of the event's ``attributes``
# dict, using the raw (string) values; casting happens in Pydantic.


def _api_request_spec(a: Json) -> Json:
    return {
        "model": a["model"],
        "cost_usd": a["cost_usd"],
        "duration_ms": a["duration_ms"],
        "input_tokens": a["input_tokens"],
        "output_tokens": a["output_tokens"],
        "cache_read_tokens": a["cache_read_tokens"],
        "cache_creation_tokens": a["cache_creation_tokens"],
    }


def _api_error_spec(a: Json) -> Json:
    return {
        "model": a["model"],
        "error": a["error"],
        "status_code": a["status_code"],
        "attempt": a["attempt"],
        "duration_ms": a["duration_ms"],
    }


def _tool_decision_spec(a: Json) -> Json:
    return {
        "tool_name": a["tool_name"],
        "decision": a["decision"],
        "source": a["source"],
    }


def _tool_result_spec(a: Json) -> Json:
    spec: Json = {
        "tool_name": a["tool_name"],
        "success": a["success"],
        "duration_ms": a["duration_ms"],
    }
    if "tool_result_size_bytes" in a:  # Trap 5: nullable — omit when absent.
        spec["result_size_bytes"] = a["tool_result_size_bytes"]
    return spec


def _user_prompt_spec(a: Json) -> Json:
    return {"prompt_length": a["prompt_length"]}


# body ("claude_code.<event.name>") → (model class, attribute-extraction fn)
REGISTRY: dict[str, tuple[type[ParsedEvent], Callable[[Json], Json]]] = {
    "claude_code.api_request": (ApiRequest, _api_request_spec),
    "claude_code.api_error": (ApiError, _api_error_spec),
    "claude_code.tool_decision": (ToolDecision, _tool_decision_spec),
    "claude_code.tool_result": (ToolResult, _tool_result_spec),
    "claude_code.user_prompt": (UserPrompt, _user_prompt_spec),
}

# ParsedEvent-to-table router (skill Section 6); used by the loader in step 1.2.
TABLE_FOR_BODY: dict[str, str] = {body: model.table for body, (model, _) in REGISTRY.items()}


def common_fields(log_event_id: str, event: Json) -> Json:
    """Extract the shared columns from a raw layer-3 event.

    Reads the REAL email from ``attributes`` (Trap 2), the CLI version from
    ``scope``, and the OS from ``resource``.
    """
    a = event["attributes"]
    scope = event.get("scope") or {}
    resource = event.get("resource") or {}
    return {
        "log_event_id": log_event_id,
        "ts": a["event.timestamp"],
        "session_id": a["session.id"],
        "user_email": a["user.email"],
        "user_id": a["user.id"],
        "terminal_type": a.get("terminal.type"),
        "cli_version": scope.get("version"),
        "os_type": resource.get("os.type"),
    }


def build_record(log_event_id: str, event: Json) -> ParsedEvent:
    """Turn one raw layer-3 event into a validated, typed model.

    Raises KeyError (missing required field) or pydantic.ValidationError (bad
    cast) — the caller translates those into a counted, logged skip.
    """
    body = event["body"]
    model, spec = REGISTRY[body]
    data = {**common_fields(log_event_id, event), **spec(event["attributes"])}
    return model.model_validate(data)
