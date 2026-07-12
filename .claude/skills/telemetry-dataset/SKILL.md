---
name: telemetry-dataset
description: >
  Complete knowledge of the Claude Code telemetry dataset: file formats, the
  three-layer JSON nesting, every event type and its fields, known data traps,
  the target DuckDB schema, and canonical query patterns. Use this skill
  whenever reading, parsing, ingesting, validating, querying, or streaming
  telemetry_logs.jsonl or employees.csv, or when writing analytics/SQL against
  the ingested tables.
---

# Claude Code Telemetry Dataset

Synthetic telemetry produced by `data/generate_fake_data.py`. Two output files
in `data/output/` (gitignored):

| File | Format | Content |
|---|---|---|
| `telemetry_logs.jsonl` | JSONL | CloudWatch-style log batches wrapping telemetry events |
| `employees.csv` | CSV | Employee directory (dimension table) |

Reference dataset parameters: `--num-users 100 --num-sessions 5000 --days 60 --seed 42`.
Date range always **ends 2026-02-01 UTC** and spans `--days` backwards.

## 1. Three-layer structure of telemetry_logs.jsonl — CRITICAL

Each **line** is a JSON batch. Each batch contains `logEvents`. Each log
event's `message` field is a **JSON-encoded STRING** that must be parsed
again to obtain the actual telemetry event. Two `json.loads` deep:

```
line (JSON)                          ← layer 1: batch
└── logEvents[]                      
    ├── id          (string, 56–57 digit number — unique per log event)
    ├── timestamp   (epoch milliseconds, int)
    └── message     (STRING containing JSON)   ← layer 2
        └── parsed message           ← layer 3: the telemetry event
            ├── body        e.g. "claude_code.api_request"
            ├── attributes  {…}  ← all analytical fields live here
            ├── scope       {name, version}
            └── resource    {host/os/user environment}
```

Batch envelope fields (layer 1): `messageType` ("DATA_MESSAGE"), `owner`,
`logGroup` ("/claude-code/telemetry"), `logStream` ("otel-collector"),
`subscriptionFilters`, `logEvents`, plus partition helpers `year`, `month`,
`day` (derived from the batch's first event).

Worked parsing example (Python):

```python
import json

with open("data/output/telemetry_logs.jsonl") as f:
    for line in f:
        batch = json.loads(line)                    # layer 1
        for log_event in batch["logEvents"]:
            event = json.loads(log_event["message"]) # layers 2→3
            body = event["body"]                     # event type
            attrs = event["attributes"]              # analytical fields
            dedup_key = log_event["id"]              # idempotency key
```

DuckDB can also do this natively:

```sql
SELECT le.id,
       json_extract_string(le.message, '$.body') AS body,
       json_extract(le.message, '$.attributes')  AS attributes
FROM (
  SELECT unnest(logEvents) AS le
  FROM read_json_auto('data/output/telemetry_logs.jsonl', format='newline_delimited')
);
```

## 2. Common attributes (present in EVERY event)

| Attribute | Type as stored | Notes |
|---|---|---|
| `event.timestamp` | string | `YYYY-MM-DDTHH:MM:SS.mmmZ`, UTC. Parse with `%Y-%m-%dT%H:%M:%S.%fZ` |
| `event.name` | string | short type: `api_request`, `tool_decision`, `tool_result`, `user_prompt`, `api_error` |
| `session.id` | string | UUID; groups events of one coding session |
| `user.id` | string | sha256 hex of email (stable per user) |
| `user.email` | string | REAL join key to employees.csv |
| `user.account_uuid` | string | UUID |
| `organization.id` | string | UUID (one per user in synthetic data) |
| `terminal.type` | string | vscode, pycharm, WarpTerminal, webstorm, iTerm2, Terminal, intellij, cursor, goland |

`scope`: `{name: "com.anthropic.claude_code.events", version: "<CLI version>"}`.
`resource`: `host.arch`, `host.name`, `os.type` (darwin/linux/windows),
`os.version`, `service.name`, `service.version`, `user.practice`,
`user.profile`, `user.serial`, and `user.email` which is **always empty** —
see Traps.

## 3. Event types and their specific attributes

`body` = `claude_code.<event.name>`.

### claude_code.api_request  (one Claude API call)
| Field | Stored as | Meaning |
|---|---|---|
| `model` | string | e.g. `claude-haiku-4-5-20251001`, `claude-opus-4-6`, `claude-opus-4-5-20251101`, `claude-sonnet-4-5-20250929`, `claude-sonnet-4-6` |
| `cost_usd` | **string** float | request cost |
| `duration_ms` | **string** int | request latency |
| `input_tokens` | **string** int | non-cached input |
| `output_tokens` | **string** int | ≥1 |
| `cache_read_tokens` | **string** int | cache hits (large for Opus/Sonnet: ~70k avg) |
| `cache_creation_tokens` | **string** int | cache writes |

### claude_code.api_error  (failed API call; a retry api_request follows)
| Field | Stored as | Meaning |
|---|---|---|
| `error` | string | message, e.g. "Request was aborted.", rate-limit text |
| `status_code` | string | `"429"`, `"400"`, `"500"`, `"401"`, or literal `"undefined"` — NOT always numeric |
| `attempt` | **string** int | 1–3 |
| `model` | string | model attempted |
| `duration_ms` | **string** int | time to failure |

### claude_code.tool_decision  (permission decision BEFORE a tool runs)
| Field | Stored as | Meaning |
|---|---|---|
| `tool_name` | string | Read, Bash, Edit, Grep, Glob, mcp_tool, Write, TodoWrite, TaskUpdate, Task, TaskCreate, AskUserQuestion, WebFetch, ToolSearch, WebSearch, NotebookEdit, ExitPlanMode |
| `decision` | string | `accept` \| `reject` |
| `source` | string | `config`, `user_temporary`, `user_permanent`, `user_reject`. `reject` ⇔ `source == "user_reject"` |

### claude_code.tool_result  (outcome AFTER an accepted tool ran)
| Field | Stored as | Meaning |
|---|---|---|
| `tool_name` | string | as above |
| `success` | **string** bool | `"true"` / `"false"` |
| `duration_ms` | **string** int | execution time (Task avg ≈ 476s, Read avg ≈ 34ms — huge spread) |
| `decision_type` | string | `accept` (mirrors the decision) |
| `decision_source` | string | mirrors decision source |
| `tool_result_size_bytes` | **string** int | OPTIONAL — present in ~30% of events only |

### claude_code.user_prompt  (user sent a message)
| Field | Stored as | Meaning |
|---|---|---|
| `prompt` | string | ALWAYS `"<REDACTED>"` — never analyze content |
| `prompt_length` | **string** int | real; lognormal, p50≈128, p90≈2969 chars |

## 4. employees.csv (dimension table)

```
email,full_name,practice,level,location
```
- `practice`: Platform Engineering, Data Engineering, ML Engineering, Backend Engineering, Frontend Engineering
- `level`: L1–L10 (bell curve centered L4–L6)
- `location`: United States, Germany, United Kingdom, Poland, Canada
- Join: `employees.email = attributes."user.email"` (exact match, synthetic `@example.com` addresses)

## 5. TRAPS — read before writing any ingestion or query code

1. **Every numeric field in `attributes` is a STRING** (`"cost_usd": "0.0712"`,
   `"success": "true"`). Cast explicitly at ingestion (Pydantic validators /
   `TRY_CAST` in SQL). Never aggregate raw attribute values.
2. **`resource["user.email"]` is always `""`.** The usable email is
   `attributes["user.email"]`. Joining on the resource field yields nothing.
3. **Rejected tools produce NO tool_result event.** ~2% of decisions are
   rejections; the funnel is: decisions → accepted (~98%) → succeeded.
   Never inner-join decisions to results without accounting for this.
4. **`status_code` can be the literal string `"undefined"`** — do not cast the
   column to integer; keep as text or use TRY_CAST with NULL fallback.
5. **`tool_result_size_bytes` is present in only ~30% of tool_result events** —
   treat as nullable.
6. **`prompt` is always redacted.** Any feature built on prompt text is
   invalid; use `prompt_length` only.
7. **api_error events are followed by a retry api_request** within the same
   session — raw request counts include retries by design; note this when
   reporting request volumes.
8. **Dedup / idempotency key = `logEvents[].id`** (unique 56–57 digit string).
   Ingestion MUST be idempotent: re-running ingest or replaying the stream
   must not duplicate rows (PRIMARY KEY or anti-join on this id).
9. **Timestamps:** `attributes["event.timestamp"]` (string, ms precision, UTC)
   and `logEvents[].timestamp` (epoch ms) encode the same instant. Store as
   TIMESTAMP (UTC).
10. **`service.name` is the literal `"claude-code-None"`** — a known artifact,
    not a parsing bug.

## 6. Target DuckDB schema

One fact table per event type + one dimension. All casts done at ingestion;
fact tables contain properly typed columns only.

```sql
CREATE TABLE employees (
  email TEXT PRIMARY KEY, full_name TEXT, practice TEXT,
  level TEXT, location TEXT
);

-- shared columns on every fact table:
--   log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
--   user_email TEXT, user_id TEXT, terminal_type TEXT,
--   cli_version TEXT, os_type TEXT

CREATE TABLE api_requests (
  log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
  user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT,
  os_type TEXT,
  model TEXT, cost_usd DOUBLE, duration_ms BIGINT,
  input_tokens BIGINT, output_tokens BIGINT,
  cache_read_tokens BIGINT, cache_creation_tokens BIGINT
);

CREATE TABLE api_errors (
  log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
  user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT,
  os_type TEXT,
  model TEXT, error TEXT, status_code TEXT, attempt SMALLINT,
  duration_ms BIGINT
);

CREATE TABLE tool_decisions (
  log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
  user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT,
  os_type TEXT,
  tool_name TEXT, decision TEXT, source TEXT
);

CREATE TABLE tool_results (
  log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
  user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT,
  os_type TEXT,
  tool_name TEXT, success BOOLEAN, duration_ms BIGINT,
  result_size_bytes BIGINT  -- nullable
);

CREATE TABLE user_prompts (
  log_event_id TEXT PRIMARY KEY, ts TIMESTAMP, session_id TEXT,
  user_email TEXT, user_id TEXT, terminal_type TEXT, cli_version TEXT,
  os_type TEXT,
  prompt_length BIGINT
);
```

DuckDB constraint: **single writer process**. All writes (batch ingest AND the
Redpanda consumer) happen inside the FastAPI process; never open a second
write connection from another process.

## 7. Canonical query patterns

Cost & tokens by model:
```sql
SELECT model, COUNT(*) AS requests, SUM(cost_usd) AS cost,
       SUM(input_tokens) AS input_tok, SUM(output_tokens) AS output_tok
FROM api_requests GROUP BY model ORDER BY cost DESC;
```

Cache efficiency (headline metric — cache reads dwarf fresh input for
Opus/Sonnet):
```sql
SELECT model,
       SUM(cache_read_tokens)::DOUBLE /
       NULLIF(SUM(cache_read_tokens + input_tokens), 0) AS cache_read_share
FROM api_requests GROUP BY model;
```

Tool acceptance funnel (respects Trap 3):
```sql
SELECT d.tool_name,
       COUNT(*)                                  AS decided,
       COUNT(*) FILTER (d.decision = 'accept')   AS accepted,
       (SELECT COUNT(*) FROM tool_results r
         WHERE r.tool_name = d.tool_name AND r.success) AS succeeded
FROM tool_decisions d GROUP BY d.tool_name ORDER BY decided DESC;
```

Cost by practice/level (employee join):
```sql
SELECT e.practice, e.level, SUM(a.cost_usd) AS cost,
       COUNT(DISTINCT a.user_email) AS engineers
FROM api_requests a JOIN employees e ON e.email = a.user_email
GROUP BY e.practice, e.level;
```

Activity heatmap (hour × weekday; expect strong 09–17 concentration):
```sql
SELECT dayofweek(ts) AS dow, hour(ts) AS hr, COUNT(*) AS prompts
FROM user_prompts GROUP BY dow, hr;
```

Error rate over time:
```sql
SELECT date_trunc('day', ts) AS day,
       (SELECT COUNT(*) FROM api_errors e
         WHERE date_trunc('day', e.ts) = date_trunc('day', a.ts)) * 1.0
       / COUNT(*) AS error_rate
FROM api_requests a GROUP BY 1 ORDER BY 1;
```

Session depth (turns per session):
```sql
SELECT session_id, COUNT(*) AS turns
FROM user_prompts GROUP BY session_id;
-- lognormal: median ~4-5 turns, long tail, hard cap 100
```

## 8. Expected distributions — use for ingestion validation

After ingesting the reference dataset, sanity checks should approximately hold:
- Request share by model ≈ haiku-4-5 39%, opus-4-6 22%, opus-4-5 20%,
  sonnet-4-5 17%, sonnet-4-6 2%
- Tool volume: Read and Bash dominate (~30% and ~28% of tool decisions)
- Tool success: Read ≈98.6%, Bash ≈93.3% (lowest), most others ≈99%
- Decision rejection rate ≈2% (`user_reject`)
- api_error frequency ≈1.2% of API cycles
- ~70% of sessions start 09:00–17:59 UTC
- All timestamps within (2026-02-01 − `--days`) … 2026-02-01
- The generator prints per-type event counts and total cost at the end of its
  run — ingested row counts and SUM(cost_usd) MUST match that summary.

## 9. Streaming mode notes

The Redpanda replayer publishes **layer-3 event JSON** (one telemetry event
per Kafka message, with the original `logEvents[].id` carried in the message
key or an `_id` field). The consumer applies the SAME parsing, casting,
validation, and dedup logic as batch ingest — one shared ingestion module,
two entry points. Replay must be idempotent end to end: consuming the same
topic twice must leave row counts unchanged.
