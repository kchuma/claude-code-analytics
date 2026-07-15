"""Replayer unit tests (roadmap step 5.1) — pure parsing + timing, no broker."""

from __future__ import annotations

import json

from app.streaming.replayer import compute_wall_delay, iter_stream_messages

T0 = "2026-01-01T00:00:00.000Z"
T1_DAY = "2026-01-02T00:00:00.000Z"
T0_1S = "2026-01-01T00:00:01.000Z"


def _event(log_id: str, ts: str) -> dict[str, object]:
    return {
        "body": "claude_code.api_request",
        "attributes": {"event.timestamp": ts, "session.id": "s", "user.email": "a@x"},
    }


def _batch_line(events: list[tuple[str, dict[str, object]]]) -> str:
    return json.dumps({
        "logEvents": [
            {"id": log_id, "timestamp": 1, "message": json.dumps(ev)} for log_id, ev in events
        ]
    })


def test_iter_stream_messages_carries_key_and_id() -> None:
    line = _batch_line([("111", _event("111", T0)), ("222", _event("222", T0_1S))])
    messages = list(iter_stream_messages([line]))
    assert len(messages) == 2
    key, value, ts = messages[0]
    assert key == "111"
    assert value["_id"] == "111"
    assert value["body"] == "claude_code.api_request"
    assert ts == T0


def test_wall_delay_zero_cases() -> None:
    assert compute_wall_delay(None, T1_DAY, 30.0) == 0.0
    assert compute_wall_delay(T0, T1_DAY, 0.0) == 0.0  # speed 0 disables pacing


def test_wall_delay_scales_with_speed() -> None:
    # one simulated day at 30 wall-seconds/day, unclamped, equals 30s
    assert compute_wall_delay(T0, T1_DAY, 30.0, max_sleep=100.0) == 30.0
    # one simulated second at 86400 wall-seconds/day equals 1s
    assert compute_wall_delay(T0, T0_1S, 86_400.0, max_sleep=100.0) == 1.0


def test_wall_delay_is_clamped() -> None:
    assert compute_wall_delay(T0, T1_DAY, 30.0, max_sleep=1.0) == 1.0
