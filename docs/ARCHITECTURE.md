# Architecture

## Overview

A single pipeline turns raw Claude Code telemetry into interactive analytics. The
same **ingestion core** feeds two entrypoints — a batch CLI and a streaming
consumer — so batch and live data are validated and stored identically
(ADR-0005). DuckDB is the embedded analytical store (ADR-0001); FastAPI serves
typed metrics; a React SPA renders them.

## Data flow

```
                data/generate_fake_data.py
                          │
                          ▼
        telemetry_logs.jsonl  +  employees.csv
                          │
        ┌─────────────────┴───────────────────────────┐
        │ BATCH path                                    │ STREAM path (live profile)
        │                                               │
        │                                     replayer ──▶ Redpanda topic
        │                                    (time-compressed,  "telemetry.events"
        │                                     keyed by log id)      │
        ▼                                                           ▼
   ingest CLI  ─────────────┐                     in-process consumer (thread
   (app.ingest.cli)         │                      in the FastAPI lifespan)
        │                   │                                       │
        ▼                   ▼                                       ▼
   ┌───────────────────────────────────────────────────────────────────┐
   │  SHARED INGESTION CORE  (app.ingest)                               │
   │  parse 3 layers → Pydantic validate/cast → route → idempotent      │
   │  upsert on log_event_id (ON-CONFLICT anti-join)                    │
   └───────────────────────────────────────────────────────────────────┘
                          │  (single writer — ADR-0001)
                          ▼
                     ┌─────────┐
                     │ DuckDB  │  6 typed fact/dim tables + derived `anomalies`
                     └─────────┘
                          │
                          ▼
        FastAPI  /api/v1  (app.api)  ──── SSE /stream ───┐
        meta · metrics · manager · finops · devex ·      │
        stats · ml · forecast                            │
                          │                               │
                          ▼                               ▼
                React + MUI + ECharts SPA  (Manager / FinOps / DevEx / Live)
```

### The three-layer parse (the core data challenge)

Each JSONL line is a CloudWatch-style **batch**; its `logEvents[]` each carry a
`message` that is a **JSON-encoded string**; parsing that yields the actual
telemetry **event**. The parser (`app/ingest/parser.py`) walks all three layers,
counts and skips malformed input, and hands decoded events to the validator.

### Idempotency & the single-writer rule

Every fact row is keyed on `logEvents[].id`. The loader inserts set-based with an
anti-join, so re-running batch ingest or replaying the Kafka topic never changes
row counts. DuckDB allows one writer, so **all** writes go through one process: the
ingest CLI in batch mode, or the FastAPI process (whose consumer thread writes)
in streaming mode. The API opens the database read-only unless `STREAM_ENABLED=1`.

## Module map

### Backend (`backend/app`)
| Module | Responsibility |
|---|---|
| `ingest/parser.py` | three-layer parse, `validate_event` core, `IngestStats` skip policy |
| `ingest/models.py` | Pydantic model per event type (string→typed casts, traps), table router |
| `ingest/schema.py` | DuckDB DDL (6 tables) |
| `ingest/loader.py` | set-based idempotent loader, employee loader, counts/cost |
| `ingest/cli.py` | batch entrypoint |
| `analytics/quality.py` | 12 distribution checks with tolerance bands |
| `analytics/stats.py` | histograms, Spearman, mean-CI, seasonal decomposition |
| `analytics/anomaly.py` | per-user-day features, IsolationForest + z-score, persistence |
| `analytics/forecast.py` | Holt-Winters forecast + band + backtest MAPE |
| `api/app.py` | app factory, lifespan (connection + optional consumer), CORS |
| `api/filters.py` | global filter params → JOIN/WHERE builder |
| `api/routes/*` | meta, metrics, manager, finops, devex, stats, ml, forecast, stream |
| `streaming/replayer.py` | JSONL → Kafka producer (time-compressed) |
| `streaming/consumer.py` | in-process consumer, `LiveStats`, graceful degradation |

### Frontend (`frontend/src`)
| Module | Responsibility |
|---|---|
| `api/types.ts`, `api/client.ts` | typed mirror of Pydantic models + fetch client |
| `hooks/useApi.ts`, `hooks/useSSE.ts` | data fetching (loading/error/abort) and SSE |
| `state/filters.tsx` | global filter context |
| `components/*` | layout, filter bar, charts (ECharts), insights, tiles |
| `views/*` | Manager, FinOps, DevEx, Live |

## Technology choices (ADRs)

| # | Decision | Why |
|---|---|---|
| [0001](adr/0001-duckdb-embedded-olap.md) | DuckDB | embedded columnar OLAP, native JSON, single-file, fast group-bys |
| [0002](adr/0002-no-deep-learning.md) | classical ML only | small tabular data; explainable + deterministic |
| [0003](adr/0003-monorepo-single-command.md) | monorepo + Compose | one clone, one command |
| [0004](adr/0004-redpanda-streaming.md) | Redpanda | a real Kafka pipeline, not a fake ticker |
| [0005](adr/0005-one-ingestion-module-two-entrypoints.md) | one ingestion core | batch == stream semantics |
| [0006](adr/0006-isolationforest.md) | IsolationForest + z-score | unsupervised, explainable anomalies |

## Error handling & validation

- Malformed batch lines / events are logged, counted, and skipped — never fatal.
- Numeric/boolean attributes are strings in the source; all casts happen at
  ingestion via Pydantic, so fact tables hold typed columns only.
- API validates query params (bad dates → 422) and returns structured errors,
  never stack traces.
- The streaming consumer degrades gracefully when the broker is down (warn +
  exponential backoff) while the API keeps serving batch data.
