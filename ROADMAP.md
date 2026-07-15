# ROADMAP.md — Step-Gated Implementation Plan

How this file works (see CLAUDE.md, "Workflow — step gate"):

- Steps are executed strictly in order, ONE per session.
- Each step lists Goal, Deliverables, and **Acceptance criteria** — the
  checks the human runs before approving.
- `[ ]` = not started · `[~]` = built, awaiting human review · `[x]` = human-approved.
- Only the human flips a box to `[x]`. The agent may set `[~]`.
- If a step proves wrongly scoped, the agent stops and proposes a change here
  instead of improvising.

Requirement traceability: every mandatory assignment requirement and all four
optional enhancements map to at least one step (map in Section "Coverage").

---

## Phase 0 — Foundation & agent setup

### [x] 0.1 Repository scaffold
**Goal:** Monorepo skeleton matching CLAUDE.md layout.
**Deliverables:** `backend/` (uv project, FastAPI dep, empty app packages,
pytest wired), `frontend/` (Vite + React + TS strict + MUI + ECharts +
Vitest), `data/` (generator script moved in, `output/` gitignored),
`docs/adr/` with template, `.env.example` (ports, data paths, Kafka
bootstrap, replay speed), `.gitignore`, root `README.md` stub with
quick-start placeholder.
**Acceptance:** `uv run pytest` passes (1 placeholder test); `npm run build`
succeeds in `frontend/`; `git status` clean after
`python3 data/generate_fake_data.py --num-users 100 --num-sessions 5000 --days 60`
(output ignored); `.env.example` has a comment per variable.

### [x] 0.2 Founding ADRs
**Goal:** Record the pre-made architecture decisions before code exists.
**Deliverables:** `0001-duckdb-embedded-olap.md` (vs Postgres/Mongo/ClickHouse),
`0002-no-deep-learning.md` (sklearn/statsmodels vs PyTorch/TF),
`0003-monorepo-single-command.md`, `0004-redpanda-streaming.md`
(vs HTTP+SSE-only; includes DuckDB single-writer consequence),
`0005-one-ingestion-module-two-entrypoints.md`. Each: context, options,
decision, consequences; status `proposed`.
**Acceptance:** Human reads all five, can retell each in two sentences,
flips statuses to `accepted`.

---

## Phase 1 — Ingestion & storage

### [x] 1.1 Parsing & validation core
**Goal:** The single shared ingestion module (CLAUDE.md rule 5).
**Deliverables:** `backend/app/ingest/`: three-layer parser
(batch → logEvents → event JSON), Pydantic models per event type with all
casts from the `telemetry-dataset` skill (Sections 2–3), a
`ParsedEvent`-to-table router, malformed-input policy (log, count, skip),
unit tests: happy path per event type, string→number casting, `"undefined"`
status_code, missing optional `tool_result_size_bytes`, malformed JSON line,
unknown event type.
**Acceptance:** `uv run pytest backend/tests/test_ingest*` green; feeding a
deliberately corrupted 10-line sample yields correct skip-count and zero
crashes.

### [x] 1.2 DuckDB schema & idempotent loader
**Goal:** Typed storage exactly per skill Section 6.
**Deliverables:** schema migration/init module; loader with dedup on
`log_event_id` (idempotent upsert or anti-join insert); `employees.csv`
loader; ingest CLI: `uv run python -m app.ingest.cli --file … --employees …`
printing per-table row counts and skip stats.
**Acceptance:** Running the CLI **twice** on the same file leaves all row
counts unchanged (idempotency proof). Row counts per event type match the
generator's printed summary exactly; `SELECT SUM(cost_usd) FROM api_requests`
matches the generator's "Total simulated cost" to the cent.

### [x] 1.3 Data quality report & distribution checks
**Goal:** Automated proof the ingest is faithful (skill Section 8).
**Deliverables:** `analytics/quality.py` producing a report: model share,
tool volume ranking, rejection rate (~2%), Bash success (~93%), business-hours
share (~70%), timestamp range bounds, null/skip counts; exposed later via API.
Tests assert the reference-seed dataset falls within tolerance bands.
**Acceptance:** Report runs in <10 s; all checks pass on the reference
dataset; human spot-checks two numbers by hand against raw JSONL.

---

## Phase 2 — Analytics API

### [x] 2.1 API skeleton & core metrics
**Goal:** FastAPI app with the metric endpoints all dashboards share.
**Deliverables:** app factory, DuckDB connection lifecycle (single writer),
`/api/v1/health`, `/api/v1/meta` (date range, totals), global filter params
(`from`, `to`, `practice`, `level`, `location`, `model`) applied uniformly;
endpoints: cost/tokens by model & over time, cache-efficiency by model,
request & error volumes over time. Pydantic response models; error handler
returning structured errors. Tests via httpx AsyncClient.
**Acceptance:** OpenAPI at `/docs` complete and accurate; two endpoint
results verified by hand-run SQL; invalid date params → 422 not 500.

### [x] 2.2 Persona endpoints
**Goal:** Everything the three dashboards need (personas from assignment).
**Deliverables:**
- Manager: adoption by practice/level/location, active users over time,
  sessions per user distribution, terminal/CLI-version breakdown.
- FinOps: cost by practice/level/user (top-N), effective-vs-nominal cost with
  cache savings estimate, daily cost trend, error-rate by status_code.
- DevEx: tool funnel (decided→accepted→succeeded, respecting Trap 3),
  tool success & duration percentiles, rejection sources, session depth
  distribution, prompt-length percentiles, hour×weekday activity heatmap.
**Acceptance:** Each endpoint has a test; funnel numbers cross-checked: for
every tool, `succeeded ≤ accepted ≤ decided`; percentile endpoints return
p50/p90/p99.

### [x] 2.3 Advanced statistics endpoints  (Optional enhancement: advanced stats)
**Goal:** The stats deep-dive layer.
**Deliverables:** distribution endpoints (histogram bins for tokens,
duration, prompt_length), level-vs-usage correlation (Spearman via scipy),
practice cost comparison with confidence note, weekly seasonality
decomposition of daily cost (statsmodels).
**Acceptance:** Correlation endpoint returns coefficient + p-value; human
confirms lognormal shape visible in prompt-length histogram bins.

---

## Phase 3 — Dashboard frontend

### [x] 3.1 App shell & API layer
**Goal:** Navigable SPA with typed API client.
**Deliverables:** MUI layout (sidebar: Manager / FinOps / DevEx / Live),
global filter bar (date range, practice, level, location) wired to all views,
`src/api/` typed client mirroring Pydantic models, loading/error states,
dark/light per MUI defaults.
**Acceptance:** `npm run build` clean, no `any`; filter change refetches all
visible charts; killing the backend shows error states, not blank screens.

### [x] 3.2 Manager & FinOps views
**Deliverables:** Manager: adoption trend, practice/level breakdown bars,
active-user tiles, terminal share donut. FinOps: daily cost line with model
split, cost-by-practice, top-10 users table, cache-savings tile, error-rate
strip. Each view starts with a **Key Insights panel**: 3–5 auto-computed,
plainly worded findings (e.g. "Opus models are N% of requests but M% of
spend; cache reads reduce effective cost by ~K%").
**Acceptance:** Numbers on tiles match API responses; insights update with
filters; human confirms each chart answers a stated persona question — any
chart that answers nothing gets cut.

### [x] 3.3 DevEx view
**Deliverables:** tool funnel visualization, success-rate ranked bars
(Bash visibly lowest), duration percentile chart (log scale — Task vs Read
spread), hour×weekday ECharts heatmap, session-depth histogram,
prompt-length histogram.
**Acceptance:** Heatmap shows the 09–17 concentration; funnel matches 2.2
cross-check; all charts labeled with units.

---

## Phase 4 — ML  (Optional enhancements: anomaly detection + predictive)

### [x] 4.1 Anomaly detection
**Goal:** Per-user daily cost/usage anomalies.
**Deliverables:** `analytics/anomaly.py`: feature build (per user-day: cost,
requests, error count, off-hours share), IsolationForest + a simple robust
z-score fallback, persisted anomaly table, `/api/v1/anomalies` (score,
contributing features, plain-language reason), FinOps view panel listing
anomalies with drill-down to the user's day. ADR `0006-isolationforest.md`.
**Acceptance:** Re-running detection is deterministic (fixed random_state);
human inspects top-3 anomalies and confirms they're visibly unusual in the
raw data; test with an injected synthetic spike flags it.

### [ ] 4.2 Cost forecasting
**Goal:** Daily total-cost forecast with weekly seasonality.
**Deliverables:** Holt-Winters (statsmodels) on daily cost, 14-day forecast
with confidence band, backtest (last 7 days held out, MAPE reported),
`/api/v1/forecast/cost`, FinOps chart overlaying history + forecast + band.
**Acceptance:** Backtest MAPE reported honestly in AI_USAGE.md and shown in
the UI tooltip; forecast visibly tracks the weekday/weekend pattern.

---

## Phase 5 — Real-time streaming  (Optional enhancement: streaming)

### [ ] 5.1 Redpanda + replayer
**Goal:** Simulated live event source (source is simulated; the pipeline is real).
**Deliverables:** Redpanda service in compose (healthcheck, single node);
replayer service: reads JSONL, flattens to layer-3 events, publishes to topic
`telemetry.events` keyed by `logEvents[].id`, time-compressed
(`REPLAY_SPEED` env, e.g. 1 day → 30 s), resumable, exits cleanly at EOF.
**Acceptance:** `docker compose up redpanda replayer` streams; `rpk topic
consume telemetry.events` shows valid event JSON at expected rate.

### [ ] 5.2 Consumer inside FastAPI + SSE
**Goal:** Live ingestion + push to browser, honoring single-writer.
**Deliverables:** background consumer task in the FastAPI lifespan (same
ingestion module as batch — CLAUDE.md rule 5), incremental DuckDB inserts
with dedup, `/api/v1/stream` SSE endpoint broadcasting rolling aggregates
(events/min, cost today, last anomaly), graceful degradation when Kafka is
down (API still serves batch data; log a warning, retry with backoff).
**Acceptance:** THE idempotency test — reset consumer offsets and replay the
full topic a second time: row counts unchanged. Kill Redpanda mid-run:
API stays up; restart: consumption resumes.

### [ ] 5.3 Live dashboard view
**Deliverables:** "Live" view: ticking events/min sparkline, running cost
counter, live model-mix, anomaly alert toast; SSE reconnect logic; "replay
finished" state.
**Acceptance:** Human watches numbers move during a replay; DB totals after
replay equal batch-ingest totals of the same file.

---

## Phase 6 — Packaging, docs, presentation

### [ ] 6.1 Single-command run
**Goal:** The assignment's start requirement, end to end.
**Deliverables:** full compose: redpanda, backend (auto-runs schema init +
batch ingest of `data/output/` if present, or a bundled small sample),
frontend (built, served), replayer (profile `live`, opt-in:
`docker compose --profile live up`); Makefile or `run.sh` documenting
`generate-data`, `up`, `up-live`, `test`.
**Acceptance:** **Fresh `git clone` on a machine/dir with no caches:**
documented commands → dashboard with data at `localhost` in under ~3 min.
Performed twice. This step fails until that's true.

### [ ] 6.2 Documentation set
**Deliverables:** README (what/why/quick-start/screenshots), ARCHITECTURE.md
(diagram: replayer→Redpanda→FastAPI(consumer)→DuckDB→SPA; batch path;
module map), AI_USAGE.md finalized (per-phase log + planning-chat paragraph +
why-no-subagents note), ADR index, final ADR status pass.
**Acceptance:** A reader who knows nothing about the project can explain the
data flow after README+ARCHITECTURE only; every README command copy-pastes
successfully.

### [ ] 6.3 Presentation
**Deliverables:** short deck (10–12 slides): problem → architecture →
agent setup & how it was tuned (CLAUDE.md/skill/commands/hooks, with one
concrete before/after example) → key findings (from Insights panels) →
ML results → live demo script (replay running) → what I'd do differently.
**Acceptance:** Human can present it in under 10 minutes without notes.

---

## Phase 7 — Defense prep (HUMAN ONLY — no agent session)

### [ ] 7.1 Ownership pass
Read every module; for any file you can't explain, open an agent session to
simplify it (that's a legitimate roadmap amendment). Write a private cheat
sheet: each ADR in two sentences, three problems hit + fixes (source:
AI_USAGE.md), what you'd change with more time.
**Acceptance:** You can answer, cold: why DuckDB; why no PyTorch; how
idempotency works in both paths; what the single-writer constraint caused;
how the funnel respects missing tool_results.

---

## Coverage — requirement → step

| Assignment requirement | Steps |
|---|---|
| Ingest / process / clean | 1.1, 1.2 |
| Storage & retrieval design | 1.2, 0.2 (ADR-0001) |
| Patterns, metrics, trends | 2.1–2.3, 3.2–3.3 |
| Findings informing product decisions | 3.2 Key Insights panels, 6.3 |
| Interactive dashboards, personas | 3.1–3.3, 5.3 |
| Agent setup: skill, rules, commands, hooks, reproducible | 0.1–0.2, `.claude/`, CLAUDE.md (pre-committed) |
| Single-command start | 6.1 |
| Error handling & validation | 1.1, 1.3, 2.1, 5.2 |
| Docs & architecture | 0.2, 6.2 |
| Presentation + LLM-usage documentation | 6.3, 6.2 (AI_USAGE.md) |
| Ownership / explainability | 7.1, ADR trail, AI_USAGE.md |
| OPT: ML predictive & anomaly | 4.1, 4.2 |
| OPT: real-time streaming | 5.1–5.3 |
| OPT: advanced statistics | 2.3 |
| OPT: programmatic API | 2.1 (`/api/v1`, OpenAPI) |
