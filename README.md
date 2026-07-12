# Claude Code Usage Analytics Platform

An end-to-end analytics platform for Claude Code telemetry: nested JSONL logs are
ingested and validated into DuckDB, served through a FastAPI analytics API, and
explored via interactive React dashboards built for three personas (engineering
Manager, FinOps, Developer Experience). A Redpanda-based streaming path, anomaly
detection, and cost forecasting extend the batch pipeline.

Built for the AI Internship Test Assignment. Architecture decisions are recorded
in `docs/adr/`; the plan lives in `ROADMAP.md`; project rules in `CLAUDE.md`.

> **Status:** scaffolding (roadmap step 0.1). The quick-start below is a
> placeholder and will become true as the pipeline lands, step by step.

## Architecture (target)

```
data/generate_fake_data.py ──► telemetry_logs.jsonl (+ employees.csv)
        │                              │
        │  batch                       │  stream (Phase 5)
        ▼                              ▼
   ingest module ◄───────────── Redpanda ◄── replayer
   (parse → validate → cast → upsert, idempotent on logEvents[].id)
        ▼
     DuckDB  ──►  FastAPI  /api/v1  ──►  React + MUI + ECharts SPA
   (single writer)   (analytics + ML)     (Manager / FinOps / DevEx / Live)
```

## Quick start (placeholder — not yet wired)

```bash
# 1. Generate the reference dataset (100 engineers, 5000 sessions, 60 days)
python3 data/generate_fake_data.py --num-users 100 --num-sessions 5000 --days 60 --output-dir data/output

# 2. Configure environment
cp .env.example .env

# 3. Launch everything (batch pipeline + dashboards)
docker compose up            # add --profile live for the streaming demo
```

## Development

```bash
# Backend (Python 3.12, managed by uv)
cd backend && uv run pytest

# Frontend (React + Vite + TypeScript)
cd frontend && npm install && npm run build
```

## Repository layout

| Path | Purpose |
|---|---|
| `backend/` | FastAPI app: `app/{ingest,api,analytics,streaming}` + `tests/` |
| `frontend/` | React + Vite + TS SPA (MUI, ECharts) |
| `data/` | Telemetry generator; `data/output/` (gitignored) holds the dataset |
| `docs/adr/` | Architecture Decision Records |
| `docs/AI_USAGE.md` | Honest log of AI-assisted development per phase |
| `.claude/` | Tuned agent setup: dataset skill, slash commands, hooks |
| `ROADMAP.md` / `CLAUDE.md` | Step-gated plan / project rules |

## Agent setup

This solution is built with a tuned Claude Code configuration committed under
`.claude/`: a `telemetry-dataset` skill encoding the data's schema and traps,
`/next-step` and `/review-step` slash commands enforcing a step gate, and hooks
that protect the raw dataset and lint edited files. See `docs/AI_USAGE.md`.
