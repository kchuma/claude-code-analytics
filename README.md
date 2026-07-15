# Claude Code Usage Analytics Platform

An end-to-end analytics platform for **Claude Code telemetry**. It ingests messy,
triple-nested JSONL logs, validates and types them into DuckDB, serves metrics
through a FastAPI API, and presents them in interactive React + ECharts dashboards
built for three personas — engineering **Manager**, **FinOps**, and **Developer
Experience**. It adds classical **ML** (anomaly detection + cost forecasting) and a
real **streaming** path (Redpanda → in-process consumer → SSE live view).

Built for the AI Internship assignment. The whole solution was produced with a
tuned Claude Code agent whose configuration is committed under `.claude/` (see
[Agent setup](#agent-setup) and [docs/AI_USAGE.md](docs/AI_USAGE.md)).

## Quick start

Requires Docker (with Compose). From a clean clone:

```bash
docker compose up --build
```

Then open:
- **Dashboards** → http://localhost:5173
- **API docs (OpenAPI)** → http://localhost:8000/docs

With no dataset present this uses a small **bundled sample** (`data/sample/`) so
the dashboards render immediately. For the full 100-engineer / 60-day dataset:

```bash
make generate-data      # writes data/output/ (~520 MB, gitignored)
docker compose up --build
```

### Live streaming demo

```bash
make up-live            # = STREAM_ENABLED=1 docker compose --profile live up --build
```

This starts Redpanda and a replayer that streams the telemetry file back in
time-compressed order; the API consumes it in-process and pushes live aggregates
to the **Live** dashboard tab over SSE.

### Common commands

```bash
make up          # backend + frontend (batch mode)
make up-live     # + Redpanda + replayer (streaming)
make down        # stop everything, remove volumes
make test        # backend pytest + frontend vitest
make generate-data
```

## Local development (without Docker)

Backend (Python 3.12, managed by [uv](https://docs.astral.sh/uv/)):

```bash
cd backend
uv run python -m app.ingest.cli \
  --file ../data/sample/telemetry_logs.jsonl \
  --employees ../data/sample/employees.csv \
  --db ../data/telemetry.duckdb          # ingest (idempotent)
uv run python -m app.analytics.quality --db ../data/telemetry.duckdb   # data-quality report
uv run python -m app.analytics.anomaly --db ../data/telemetry.duckdb   # anomaly detection
DUCKDB_PATH=../data/telemetry.duckdb uv run uvicorn app.main:app --port 8000
uv run pytest                              # 80 tests
```

Frontend (React + Vite + TypeScript):

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173  (expects the API on :8000)
npm run build      # type-check (strict) + production bundle
npm run test       # vitest
```

## What the dashboards show

| View | For | Highlights |
|---|---|---|
| **Manager** | Eng. leadership | adoption by practice/level, active users over time, editor share, KPI tiles, auto **Key Insights** |
| **FinOps** | Cost owners | cost by model/practice, top-10 spenders, cache-savings, error rate, **14-day cost forecast** with band, **anomaly** table |
| **DevEx** | Platform/DevEx | tool **funnel** (decided→accepted→succeeded), success bars, duration percentiles (log), weekday×hour heatmap, session-depth & prompt-length histograms |
| **Live** | Ops (streaming) | events/min sparkline, running cost, live model mix, anomaly banner, replay-finished state |

A few findings surfaced from the reference dataset: **Opus models are ~71% of
spend** while **Haiku has the most requests but the least cost**; **cache reads
cover ~99% of Opus input** (large effective savings); **Bash is the least reliable
tool** (~93% success); activity concentrates in **09–17 UTC**; **seniority level
does not predict spend** (Spearman ≈ −0.15, p≈0.13).

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full diagram and module
map, and [docs/adr/](docs/adr/) for the decision records. In short:

```
generate_fake_data.py → telemetry_logs.jsonl + employees.csv
        │ batch                              │ stream (live profile)
        ▼                                     ▼
   ingest module  ◄───────────────  Redpanda  ◄──  replayer
   (parse 3 layers → validate/cast → idempotent upsert on logEvents[].id)
        ▼
     DuckDB  →  FastAPI /api/v1 (+ in-process consumer, SSE)  →  React SPA
```

## Repository layout

| Path | Purpose |
|---|---|
| `backend/app/ingest/` | shared parser, Pydantic models, DuckDB schema + idempotent loader, CLI |
| `backend/app/analytics/` | data-quality checks, advanced stats, anomaly detection, forecasting |
| `backend/app/api/` | FastAPI app, filters, routes (meta/metrics/personas/stats/ml/forecast/stream) |
| `backend/app/streaming/` | Redpanda replayer + in-process consumer |
| `frontend/src/` | typed API client, hooks, components, four persona views |
| `data/` | generator, bundled `sample/`, gitignored `output/` |
| `docs/` | ARCHITECTURE, ADRs, AI_USAGE |
| `.claude/` | agent setup: dataset skill, slash commands, hooks |

## Agent setup

This solution is built with a committed, reproducible Claude Code configuration:
- **`CLAUDE.md`** — project rules (fixed stack, single-writer, idempotency, no secrets).
- **`.claude/skills/telemetry-dataset/`** — a skill encoding the dataset's schema,
  the three-layer nesting, and eight data traps, plus canonical queries.
- **`.claude/commands/`** — `/next-step` and `/review-step` slash commands enforcing
  a step-gated build → verify → review loop.
- **`.claude/hooks/`** — protect the raw dataset from edits, lint changed files.

Reproduce the setup by opening this repo in Claude Code; see
[docs/AI_USAGE.md](docs/AI_USAGE.md) for the full per-phase log.

## Configuration

Copy `.env.example` to `.env` to override defaults (ports, `DUCKDB_PATH`,
`DATA_DIR`, `CORS_ORIGINS`, Kafka settings, `REPLAY_SPEED`, `STREAM_ENABLED`).
Never commit real secrets — `.env` is gitignored.
