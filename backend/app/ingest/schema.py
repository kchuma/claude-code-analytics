"""DuckDB schema: one dimension + one fact table per event type (skill Section 6).

All columns are typed; the string→type casts happen upstream in the Pydantic
models (step 1.1). `log_event_id` is the PRIMARY KEY on every fact table, which
gives us idempotency via `ON CONFLICT DO NOTHING` (Trap 8).
"""

from __future__ import annotations

import duckdb

FACT_TABLES = (
    "api_requests",
    "api_errors",
    "tool_decisions",
    "tool_results",
    "user_prompts",
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS employees (
    email    TEXT PRIMARY KEY,
    full_name TEXT,
    practice TEXT,
    level    TEXT,
    location TEXT
);

CREATE TABLE IF NOT EXISTS api_requests (
    log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
    user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT, os_type TEXT,
    model TEXT, cost_usd DOUBLE, duration_ms BIGINT,
    input_tokens BIGINT, output_tokens BIGINT,
    cache_read_tokens BIGINT, cache_creation_tokens BIGINT
);

CREATE TABLE IF NOT EXISTS api_errors (
    log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
    user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT, os_type TEXT,
    model TEXT, error TEXT, status_code TEXT, attempt SMALLINT, duration_ms BIGINT
);

CREATE TABLE IF NOT EXISTS tool_decisions (
    log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
    user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT, os_type TEXT,
    tool_name TEXT, decision TEXT, source TEXT
);

CREATE TABLE IF NOT EXISTS tool_results (
    log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
    user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT, os_type TEXT,
    tool_name TEXT, success BOOLEAN, duration_ms BIGINT, result_size_bytes BIGINT
);

CREATE TABLE IF NOT EXISTS user_prompts (
    log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
    user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT, os_type TEXT,
    prompt_length BIGINT
);
"""


def init_schema(con: duckdb.DuckDBPyConnection) -> None:
    """Create all tables if they do not already exist (idempotent)."""
    con.execute(SCHEMA_SQL)
