# CLAUDE.md — Project Rules

Analytics platform for Claude Code telemetry: ingestion → DuckDB → FastAPI →
React dashboards, plus a Redpanda streaming path. Built for the AI Internship
Test Assignment. These rules are non-negotiable invariants; the plan lives in
ROADMAP.md; dataset knowledge lives in the `telemetry-dataset` skill.

## Workflow — step gate (MOST IMPORTANT RULE)

- Work on exactly ONE unchecked ROADMAP.md step at a time, in order.
- Before coding: restate the step's acceptance criteria.
- After completing a step: run tests, self-check against the acceptance
  criteria, summarize what was built and any problems hit, then **STOP and
  wait for human review**. Never begin the next step unprompted.
- Only the human marks a step's checkbox as done.
- If a step turns out to be wrongly scoped mid-work, stop and say so —
  do not silently redefine it.

## Stack (fixed — do not substitute)

- Backend: Python 3.12, FastAPI, Pydantic v2, DuckDB, uv for dependency management
- Streaming: Redpanda (Kafka API), `confluent-kafka` client; consumer runs as
  a background task INSIDE the FastAPI process
- ML/stats: scikit-learn, statsmodels, pandas. NO deep learning frameworks
  (no PyTorch/TensorFlow) — see docs/adr/0002.
- Frontend: React 19 + Vite + TypeScript (strict), MUI, ECharts
  (`echarts-for-react`). (React 19 + MUI 9 is the current Vite template default;
  approved over the originally-planned React 18 in step 0.1, no ADR required.)
- Tests: pytest (backend), Vitest (frontend). Lint: ruff + mypy, eslint + prettier.
- Orchestration: Docker Compose; the whole system must start with
  `docker compose up` from a clean clone.

## Hard technical rules

1. Consult the `telemetry-dataset` skill before writing ANY code that touches
   the data. Its schema (Section 6) and traps (Section 5) are authoritative.
2. All numeric telemetry attributes arrive as strings — cast and validate via
   Pydantic models at ingestion. Fact tables contain typed columns only.
3. DuckDB single-writer: every write goes through the FastAPI process. Never
   open a write connection from another process or container.
4. Ingestion is idempotent, keyed on `logEvents[].id` — re-running batch
   ingest or replaying the Kafka topic must not change row counts.
5. Batch ingest and the Kafka consumer share ONE ingestion module (parse →
   validate → cast → upsert). No duplicated parsing logic.
6. Every architectural decision gets an ADR in `docs/adr/` (sequential
   numbering, status: proposed until human approval).
7. Never commit: `.env`, credentials, API keys, or anything in `data/output/`.
   Config via environment variables with defaults; keep `.env.example` current.
8. Error handling: ingestion must survive malformed lines/events — log,
   count, and skip them; report the skip count. API endpoints return proper
   HTTP errors with Pydantic error bodies, never stack traces.
9. API routes live under `/api/v1/`. OpenAPI docs must stay accurate.
10. Every backend module gets tests for its happy path plus at least the
    failure modes named in the roadmap step. Do not mark a step complete with
    failing or skipped tests.

## Repository layout

```
backend/app/{ingest,api,analytics,streaming}/   backend/tests/
frontend/src/{views,components,api}/
data/            generator + gitignored output
docs/adr/  docs/ARCHITECTURE.md  docs/AI_USAGE.md
.claude/skills/ .claude/commands/
```

## Documentation duties

- After each approved step, append to docs/AI_USAGE.md: what was built, what
  broke, how it was fixed (3–6 lines, honest, no marketing).
- Keep README.md's quick-start section true at all times — if a command in it
  would fail, fixing that outranks new features.

## Conventions

- Conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`), one
  logical change per commit, imperative mood.
- Python: type hints everywhere, ruff-clean, no bare `except`.
- TypeScript: no `any`, API types generated or hand-mirrored from Pydantic
  models in one place (`frontend/src/api/types.ts`).
- Comments explain WHY, not what. No TODO left behind in a completed step.

## Do NOT

- Do not start services, schemas, or libraries outside the fixed stack
  without an approved ADR.
- Do not analyze `prompt` content (always redacted) — `prompt_length` only.
- Do not "fix" the data generator; it is a given input.
- Do not batch multiple roadmap steps into one session, even if trivial.
