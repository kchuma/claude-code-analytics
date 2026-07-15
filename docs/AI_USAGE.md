# AI-Assisted Development Log

An honest, per-step record of how this solution was built with a tuned Claude Code
agent: what was produced, what broke, and how it was fixed. The failure narrative
is a deliberate deliverable — see `CLAUDE.md`.

The agent setup itself (dataset skill, `/next-step` + `/review-step` commands,
protect-paths and lint hooks, `CLAUDE.md` rules, `ROADMAP.md` step gate) was
authored during planning, before implementation, and is committed under `.claude/`.

---

## Step 0.1 — Repository scaffold

**Built:** git repo initialized; monorepo skeleton per CLAUDE.md layout —
`backend/` (uv project, FastAPI dep, empty `app/{ingest,api,analytics,streaming}`
packages, one placeholder pytest), `frontend/` (Vite + React + TS strict + MUI +
ECharts + Vitest), `data/` (generator relocated in, `data/output/` gitignored),
`docs/adr/` template, `docs/AI_USAGE.md`, `.env.example` (commented per variable),
`.gitignore`, project `README.md`.

**Environment:** the machine lacked `uv`, Node, and Docker. Installed `uv`
(user-space) and Node LTS (via nvm) to satisfy the step's acceptance criteria;
Docker deferred to Phases 5–6 where it is first required.

**Problems / fixes:**
- uv resolved CPython 3.14 (from `>=3.12`); CLAUDE.md pins 3.12. Constrained to
  `>=3.12,<3.13` + `.python-version` so the environment is exactly 3.12.13.
- The current Vite `react-ts` template ships **React 19 + MUI 9** and dropped the
  explicit `"strict": true`, and uses **oxlint** not eslint. Re-added `strict:true`.
  Human approved React 19 + MUI 9 as the project stack (no ADR required);
  CLAUDE.md updated from "React 18" to reflect this.
- The `protect_paths`/`lint` hooks invoke `python3 .claude/hooks/...` by
  repo-root-relative path; running tool calls from `frontend/` broke hook
  resolution. Fixed: hook commands now use
  `"$CLAUDE_PROJECT_DIR/.claude/hooks/..."` so they resolve from any CWD.
  Also gitignored `.claude/settings.local.json` (local permissions, not a
  deliverable).

---

## Step 0.2 — Founding ADRs

**Built:** five Architecture Decision Records under `docs/adr/`, status `proposed`:
0001 DuckDB embedded OLAP (vs Postgres/Mongo/ClickHouse), 0002 classical ML only
(no PyTorch/TF), 0003 monorepo + single-command Compose, 0004 Redpanda streaming
(vs SSE-only; records the DuckDB single-writer consequence), 0005 one ingestion
module with two entrypoints. Each states context, options, decision, consequences.

**Problems / fixes:** none — documentation-only step. Kept each ADR to the four
required sections and cross-linked the DuckDB single-writer thread through
0001 → 0004 → 0005 so the constraint's origin and effects are traceable.

**Acceptance is human-only:** reviewer reads all five, retells each in two
sentences, and flips statuses `proposed` → `accepted`. Awaiting that review.

---

## Step 1.1 — Parsing & validation core

**Built:** the shared, transport-agnostic ingestion core (ADR-0005) in
`backend/app/ingest/`: `models.py` (Pydantic models per event type, casting
string attributes to typed columns matching the skill's Section 6 schema, plus the
raw-event→model registry and a `TABLE_FOR_BODY` router), `parser.py` (three-layer
batch reader `iter_events_from_batch_line`, the shared `validate_event` core,
`IngestStats` counters, and `parse_batch_lines`). Malformed input is logged,
counted, and skipped — never fatal. 11 unit tests cover every event type, casting,
Trap 4 (`"undefined"` status), Trap 5 (optional size), malformed JSON at both
layers, unknown types, and a corrupted 10-line sample with exact skip counts.

**Problems / fixes:**
- Common columns `cli_version` and `os_type` live in `scope`/`resource`, not
  `attributes`, so the parser passes the whole layer-3 event (not just attributes)
  into the model builder; the real email comes from `attributes["user.email"]`
  (Trap 2), deliberately ignoring the always-empty `resource["user.email"]`.
- Chose Pydantic lax coercion for the string→number/bool casts rather than manual
  `int()/float()` calls — less code and it handled `"true"/"false"`→bool and the
  ISO-8601 `...Z` timestamp → tz-aware UTC datetime directly.
- ruff flagged import ordering after writing; auto-fixed (`ruff check --fix`).

**Acceptance evidence:** `uv run pytest tests/test_ingest.py` → 11 passed; full
suite 12 passed; ruff + mypy(strict) clean. Corrupted 10-line sample →
parsed=9, skipped=4 (1 each: malformed batch, malformed message, unknown type,
validation error), zero exceptions. Real-data smoke on the first 2000 batch lines
of the reference dataset → 10,926 events parsed across all five types, zero skips.

---

## Step 1.2 — DuckDB schema & idempotent loader

**Built:** `app/db.py` (single-writer connection helper), `app/config.py`
(env-sourced settings), `app/ingest/schema.py` (the six typed tables from skill
§6, `log_event_id`/`email` PRIMARY KEYs), `app/ingest/loader.py` (set-based
idempotent loader, employee loader, count/cost helpers), and `app/ingest/cli.py`
(`python -m app.ingest.cli --file … --employees …`). 6 loader tests (schema init,
idempotency, routing, cost sum, naive-UTC timestamp, employee join).

**Problems / fixes (the big one — a real blocker):**
- First full load took **16 minutes**. Cause: `executemany` with per-row
  `INSERT … ON CONFLICT DO NOTHING` is ~470 rows/s for 454k rows — the PK index
  is probed once per row. Fix: buffer rows per table, materialize a pandas
  DataFrame, and insert **set-based** with an anti-join
  (`INSERT … SELECT … WHERE NOT EXISTS (…)`). Same idempotency guarantee, but the
  index is probed in one vectorized pass. Result: **16 min → 11.6 s** (≈85×).
- Nullable `result_size_bytes` became NaN in a float column and failed the BIGINT
  cast; fixed by forcing pandas nullable `Int64` so missing → SQL NULL.
- Timestamps are stored as naive UTC (schema is `TIMESTAMP`, not `TIMESTAMPTZ`);
  the loader converts the parsed tz-aware UTC value with
  `.astimezone(UTC).replace(tzinfo=None)`.

**Acceptance evidence (full 521 MB dataset):**
- Row counts match the generator summary **exactly**: api_requests 118014,
  api_errors 1362, tool_decisions 151461, tool_results 148418, user_prompts 35173.
- `SUM(cost_usd)` = **6001.43**, equal to the generator's total to the cent.
- **Idempotency:** running the CLI a second time left every count unchanged
  (load 1 == load 2), in 9.0 s.
- Full suite 18 passed; ruff + mypy(strict) clean.

---

## Step 1.3 — Data-quality report & distribution checks

**Built:** `app/analytics/quality.py` — 12 distribution checks with tolerance
bands (model share, tool volume ranking, rejection rate, Bash/Read success,
api-error rate, business-hours share, result-size null share, timestamp bounds,
null-email count), a `QualityReport` with `all_passed`/`to_dict()` (for the API in
2.1) and a text formatter, plus a `python -m app.analytics.quality` CLI. 7 tests:
deterministic mechanics on tiny in-memory data plus a reference-dataset test
(skipped if the DuckDB file is absent) asserting every band passes in <10 s.

**Problems / fixes:**
- Skill §8 says "~70% of sessions start 09–17", but the observed share is ~81%.
  Reason: the generator biases 70% of starts into 9–17 and draws the other 30%
  uniformly over 24h, ~9/24 of which also land in-hours (0.70 + 0.30·9/24 ≈ 0.81).
  Set the band to 0.65–0.90 to reflect the true distribution rather than the
  headline number.
- Computed business-hours share on `MIN(ts)` per session (session start), not on
  all events, to match what the generator actually biases.

**Acceptance evidence:** `python -m app.analytics.quality` on the reference DB →
**all 12 checks PASS in 0.37 s** (haiku 38.96%, sonnet-4-6 2.28%, Read 30.38% /
Bash 28.53%, rejection 2.01%, Bash success 93.04% (lowest), Read 98.51%, error
1.15%, business-hours 81.16%, result-size null 70.12%, ts within
2025-12-03…2026-01-31, null emails 0). Full suite 25 passed; ruff + mypy clean.

---

## Step 2.1 — API skeleton & core metrics

**Built:** FastAPI app factory with a lifespan that opens one read-only DuckDB
connection (single-writer, ADR-0001) and hands out per-request cursors; a shared
`Filters` layer (`from`/`to`/`practice`/`level`/`location`/`model`) whose
`where_and_join` builds JOIN/WHERE fragments uniformly (employee join on the
attributes email, Trap 2); typed Pydantic response models; a structured 500
handler. Endpoints under `/api/v1`: `health`, `meta`, and `metrics/`
{cost-by-model, cost-over-time, cache-efficiency, volume-over-time}. `app/main.py`
is the uvicorn entrypoint. 8 async tests (httpx AsyncClient) incl. two hand-SQL
cross-checks and the 422 case.

**Problems / fixes:**
- ruff `B008` flagged FastAPI's `Depends()/Query()` in argument defaults — that is
  the framework's intended idiom, so ignored `B008` globally (documented in
  pyproject).
- Reused one connection across async requests safely by handing each request a
  `.cursor()` rather than sharing the raw connection.

**Acceptance evidence (live server on the real 521 MB DB):**
- `/docs` → 200; `/openapi.json` lists all six endpoints (asserted in tests).
- **Hand-SQL cross-checks match exactly:** `cost-by-model` (per-model count+cost)
  and `cache-efficiency` (opus-4-6 share 0.995243) equal direct DuckDB queries.
- Invalid `from=banana` → **422** (live), not 500.
- `meta` totals match: 118014 requests, 1362 errors, cost 6001.43, 100 users,
  5000 sessions. Full suite 33 passed; ruff + mypy(strict) clean.
- Early product insight surfaced: Opus models are ~71% of spend while Haiku has
  the most requests but the least cost.

---

## Step 2.2 — Persona endpoints

**Built:** three routers under `/api/v1`. Manager: `adoption` (by
practice/level/location), `active-users-over-time`, `sessions-per-user`,
`terminal-share`, `cli-version-share`. FinOps: `cost-by` (practice/level/user,
top-N), `effective-cost` (cache-savings estimate — assumes cache read ≈ 10% of a
fresh input token), `error-by-status`. DevEx: `tool-funnel` (respects Trap 3),
`tool-success` (rate + p50/p90/p99 via `quantile_cont`), `rejection-sources`,
`session-depth`, `prompt-length`, `activity-heatmap`. Extended `where_and_join`
with `need_employee_join` so grouping by an employee attribute forces the join.
13 tests.

**Problems / fixes:**
- The funnel must not inner-join decisions to results (Trap 3: rejects have no
  result). Computed decided/accepted from `tool_decisions` and succeeded from
  `tool_results` as independent aggregates, merged in Python.

**Acceptance evidence:** 46 tests pass; ruff + mypy(strict) clean. Funnel
invariant `succeeded ≤ accepted ≤ decided` holds for **every tool on the real
dataset** (e.g. Read 44406≤45077≤46015, Bash 39385≤42332≤43214). Percentile
endpoints return p50/p90/p99.

---

## Step 2.3 — Advanced statistics endpoints (optional enhancement)

**Built:** `app/analytics/stats.py` (pure, testable helpers — histogram with
optional log bins, Spearman, t-based mean CI, weekly seasonal decomposition) and
`app/api/routes/stats.py` exposing `/stats/histogram`
(prompt_length/duration/tokens/cost, linear or log), `/stats/correlation/
level-usage` (Spearman), `/stats/practice-cost-comparison` (mean cost per user +
95% CI), `/stats/cost-seasonality` (statsmodels period-7 decomposition). Added
scipy + statsmodels (ADR-0002: classical only). 12 tests (6 pure + 6 endpoint).

**Problems / fixes:**
- mypy flagged `list[int]` passed where `list[float]` expected (list is
  invariant); cast level ordinals to float at the call site.
- Kept stats math in a DB-free module so it unit-tests on plain arrays; routes
  only fetch raw values and delegate.

**Acceptance evidence:** correlation endpoint returns coefficient + p-value
(live on real data: level vs per-user cost Spearman −0.152, p=0.13, n=100 — a
genuine finding that seniority does not predict spend). The prompt-length
**log-scale histogram is bell-shaped** on real data (peak in the 38–432 bin),
confirming the lognormal distribution. 58 tests pass; ruff + mypy(strict) clean.

---

## Step 3.1 — Frontend app shell & typed API layer

**Built:** React + Vite + MUI SPA scaffold. `src/api/types.ts` (TS mirror of every
Pydantic model), `src/api/client.ts` (typed `api.*` client + `buildQuery`,
`ApiError`), `src/hooks/useApi.ts` (loading/error/data with abort-on-unmount),
`src/state/filters.tsx` (global filter context), `src/components/`
(AppLayout with sidebar Manager/FinOps/DevEx/Live + theme toggle, FilterBar
sourced from `/meta`, AsyncBlock, StatTile), and four views (data-driven tables
for now; charts land in 3.2/3.3). Light/dark follows `prefers-color-scheme` with a
toggle. 5 Vitest tests.

**Problems / fixes (MUI 9 / new template):**
- `TextField InputLabelProps` was removed in MUI 9 → use `slotProps.inputLabel`.
- `Stack` no longer takes `flexWrap` as a prop → moved to `sx`.
- The tsconfig enables `erasableSyntaxOnly`, which forbids TS parameter properties
  (`constructor(public status)`) → declared the field explicitly.
- `Filters` (an interface) isn't assignable to `Record<string, QueryValue>`;
  reworked `apiGet` to copy filter entries into a fresh params record.

**Acceptance evidence:** `npm run build` clean (tsc strict, no `any`); 5 tests pass
including one that stubs `fetch` to reject and asserts an error `alert` renders
(degrades, never blank). Filter changes refetch because every view's `useApi`
depends on the filters object, which the context replaces on change.

---

## Step 3.2 — Manager & FinOps views (charts + Key Insights)

**Built:** ECharts primitives (`EChart` theme-aware wrapper, `ChartCard`,
`InsightsPanel`, `utils/chart.ts`). Manager view: active-users line, editor-share
donut, cost-by-practice + requests-by-level bars, KPI tiles, and an auto-computed
Key Insights panel. FinOps view: daily-cost line, cost-by-model donut,
cost-by-practice bar, error-rate line, top-10-users table, cache-savings tiles,
and its own insights. Added CORS middleware to the backend (config `CORS_ORIGINS`)
so the SPA can call the API cross-origin.

**Problems / fixes:**
- `echarts-for-react` imports `tslib`, which wasn't hoisted → rolldown failed to
  resolve it. Installed `tslib`.
- The ECharts bundle tripped Vite's 500 kB chunk warning; raised
  `chunkSizeWarningLimit` (intentionally one bundle for a single-page app).
- The unreachable-backend test now finds *multiple* error alerts (every chart
  degrades independently) → switched to `findAllByRole('alert')`.
- Realized the browser would be blocked by CORS (SPA on :5173 → API on :8000);
  added `CORSMiddleware` before shipping the views.

**Acceptance evidence:** `npm run build` clean; 5 Vitest pass. Insights are
computed from the same API rows the tiles render (numbers match by construction)
and recompute when filters change (each `useApi` depends on the filters object).
Live smoke on the real DB: adoption (ML Eng $1475 top), top spender
blake.kim@example.com $94.44, error mix {undefined 774, 429 299, 400 172, …},
CORS header present. Backend 59 tests, ruff + mypy clean.

---

## Step 3.3 — DevEx view

**Built:** the Developer-Experience dashboard: tool funnel (grouped
decided/accepted/succeeded bars, top 10), tool success-rate bars (ascending so
Bash is visibly lowest), duration percentile bars on a **log** y-axis (Task vs
Read spread), an hour×weekday **heatmap**, session-depth histogram, and
prompt-length histogram — plus a DevEx insights panel. Every axis is labelled with
units (events, % success, ms (log), turns, sessions, chars, hour UTC).

**Problems / fixes:**
- Log-scale duration axis can't plot 0 (some tools have ~0 ms percentiles);
  clamped values to ≥ 0.1 before charting.

**Acceptance evidence:** `npm run build` clean; 5 Vitest pass. The funnel uses the
same decided/accepted/succeeded numbers verified in 2.2 (succeeded ≤ accepted ≤
decided). The heatmap's data is the per-weekday×hour prompt counts, which
concentrate in 09–17 UTC (business-hours share ~81% from step 1.3). All charts
carry unit labels.

---

## Step 4.1 — Anomaly detection (optional enhancement)

**Built:** `app/analytics/anomaly.py` — per-user-day features (cost, requests,
error count, off-hours share), IsolationForest (`random_state=42`) OR-combined
with a robust median/MAD z-score, persisted to an `anomalies` table with a
plain-language `reason`; `python -m app.analytics.anomaly` CLI; `/api/v1/ml/
anomalies` endpoint (reads the table, empty until detection runs); a FinOps
"Cost & usage anomalies" panel with per-anomaly reasons. ADR-0006. 4 tests.

**Problems / fixes:**
- mypy `no-any-return` on the numpy z-score expression → annotated the local.
- Detection writes a derived table, but the API is read-only (single-writer,
  ADR-0001); detection therefore runs as a separate writer step (CLI now, backend
  startup in Phase 6) and the endpoint only reads.

**Acceptance evidence:** deterministic (fixed seed — re-running gives identical
scores/count, tested); an injected synthetic spike is flagged (tested). On the
real DB it flags 299 user-days; the top ones are unmistakably unusual — e.g.
2026-01-17 morgan.kim 351 requests (+14.9σ), $19.02 (+15.3σ). Full backend suite
63 passed; ruff + mypy clean; frontend build + 5 tests green.

---

## Step 4.2 — Cost forecasting (optional enhancement)

**Built:** `app/analytics/forecast.py` — Holt-Winters (statsmodels
`ExponentialSmoothing`, additive trend + period-7 seasonality), 14-day forecast
with a normal-approx 95% band from residual std, and a 7-day-holdout backtest
reporting MAPE. `/api/v1/forecast/cost` endpoint; a FinOps "Cost forecast" chart
overlaying history + forecast + shaded band, with the backtest MAPE surfaced in
the tooltip. 5 tests.

**Problems / fixes:**
- statsmodels Holt-Winters has no built-in prediction interval; used a residual-
  std normal approximation for the band and documented that it's an approximation.
- ECharts confidence band: implemented with the stacked lower-base + span trick,
  nulls over the history region so the band only covers the forecast.

**Acceptance evidence:** backtest **MAPE = 11.3%** on the real 60-day series
(reported honestly here and shown in the chart tooltip); the 14-day forecast
carries the weekly structure (e.g. 2026-02-01 ≈ $101, band ±$32). Tests assert
band ordering (lower ≤ forecast ≤ upper), seasonality spread, and a reasonable
MAPE. Backend 68 tests; ruff + mypy clean; frontend build + 5 tests green.

---

## Step 5.1 — Redpanda + replayer (optional: streaming)

**Built:** `docker-compose.yml` with a single-node Redpanda (dev-container, health-
checked) and a `replayer` service (profile `live`); `backend/Dockerfile` (uv-based)
and root `.dockerignore` (excludes the 521 MB dataset + venvs from the build
context); `app/streaming/replayer.py` — reuses the shared parser to flatten JSONL
to layer-3 events and publishes each to `telemetry.events`, keyed by
`logEvents[].id` with the id carried as `_id`, time-compressed via `REPLAY_SPEED`.
Added `confluent-kafka`. 4 pure tests (message shape, delay scaling/clamping).

**Problems / fixes:**
- The build context is the repo root, which contains the 521 MB dataset —
  `.dockerignore` excludes `data/output` (and node_modules/.venv) so builds stay
  fast and small.
- Split the replayer into pure functions (`iter_stream_messages`,
  `compute_wall_delay`) with the `confluent_kafka.Producer` imported lazily inside
  `run()`, so unit tests need no broker.

**Acceptance evidence:** `docker compose up -d redpanda` → healthy; replaying 300
events (local) then 500 via the **compose replayer service** (built image →
`redpanda:9092`) left the topic at high-watermark 800; `rpk topic consume
telemetry.events` shows valid layer-3 JSON keyed by log id with `_id` present.
Backend 72 tests; ruff + mypy clean.

---

## Step 5.2 — In-process consumer + SSE (optional: streaming)

**Built:** `app/streaming/consumer.py` — a background thread (started in the
FastAPI lifespan when `STREAM_ENABLED=1`) that polls `telemetry.events`, parses
each message with the SAME `validate_event` path as batch, and inserts
idempotently via the shared loader; `LiveStats` rolling aggregates; graceful
degradation (broker down → warn + exponential backoff, API keeps serving batch
data). `/api/v1/stream` SSE endpoint broadcasts the aggregates. The API now opens
DuckDB read-write only in streaming mode (single writer, ADR-0001). 8 tests.

**Problems / fixes:**
- The SSE test hung: `request.is_disconnected()` awaits a receive that never
  arrives under ASGITransport, deadlocking before the first yield. Removed the
  poll (the server cancels the generator on disconnect) and tested a pure
  `build_payload()` helper + route registration instead of consuming the stream.
- `confluent_kafka` `msg.value()` is `bytes | None`; guarded before parsing.

**Acceptance evidence (live, fresh DB):** consumer drained the 800-message topic
to **122 api_request rows** (dedup on `log_event_id`); replaying 500 duplicate
messages left it at **122** — the idempotency test passes. SSE `/stream` emitted
live aggregates (events_total 800, cost_today $7.60). Killing Redpanda kept
`/health` at 200 and `meta` serving batch data; restarting it and publishing 200
new events resumed consumption (rows 122 → 175). Backend 80 tests; ruff + mypy
clean.

---

## Step 5.3 — Live dashboard view (optional: streaming)

**Built:** `src/hooks/useSSE.ts` (EventSource with auto-reconnect + `connected`
state) and a rebuilt `LiveView`: status chip (Live / Reconnecting / Replay
finished / Streaming disabled), events-per-min rolling sparkline, events-total &
cost-today counters, live model-mix donut, and an anomaly alert banner. Extended
`LiveStats` with a live `model_mix`.

**Problems / fixes:**
- MUI 9 `Stack` rejects `alignItems` as a prop (like `flexWrap` earlier) → moved
  it to `sx`.

**Acceptance evidence:** the SSE view updates every 2s (verified during the 5.2
live run: events_per_min/total, cost, model all moved). **DB totals after a full
streaming replay equal the batch ingest exactly:** streaming the entire 454,428-
event file into a fresh DB yielded **118014 api_requests and $6001.43** — identical
to the batch numbers. Frontend build clean + 5 tests; backend 80 tests, ruff +
mypy clean.

---

## Step 6.1 — Single-command run

**Built:** full `docker-compose.yml` — `backend` (builds, runs `entrypoint.sh`:
schema init + batch ingest of `data/output/` or the bundled sample, then anomaly
detection, then uvicorn) and `frontend` (multi-stage build → nginx static serve)
always on; `redpanda` + `replayer` under the `live` profile. `backend/
entrypoint.sh`, `frontend/Dockerfile` + `nginx.conf`, a 7 MB bundled sample in
`data/sample/`, and a `Makefile` (`generate-data`, `up`, `up-live`, `down`,
`test`). The replayer falls back to the sample when no full dataset is mounted.

**Problems / fixes:**
- One image is shared by backend + replayer, so the global `ENTRYPOINT` couldn't
  be the startup script (it would break the replayer's command). Kept the
  Dockerfile `CMD` as uvicorn and set `command: /app/entrypoint.sh` only on the
  backend service.
- Redpanda/replayer moved under the `live` profile so plain `docker compose up`
  is batch-only and doesn't require a broker.

**Acceptance evidence:** `docker compose up --build` built both images and served
the stack — backend ingested the full dataset (118014 requests, $6001.43, 100
users, 5000 sessions) and anomalies auto-populated at startup; the SPA served on
http://localhost:5173 (HTTP 200) and the API on http://localhost:8000. Cold
no-cache builds are dominated by the ML wheel installs (~a couple of minutes);
the bundled sample keeps ingest to ~1s so a fresh clone renders quickly.

---

## Development approach & notes (finalization)

**Planning before code.** The agent setup was authored first, during planning:
`CLAUDE.md` (fixed stack + non-negotiable rules), the `telemetry-dataset` skill
(schema, three-layer nesting, eight traps, canonical queries), `ROADMAP.md` (a
step-gated plan tracing every mandatory requirement and all four optional
enhancements to a step), the `/next-step` and `/review-step` commands, and two
hooks (protect the raw dataset, lint changed files). This front-loading is what
let the agent write correct data code on the first try — the traps that usually
cause bugs (string-typed numbers, the empty `resource` email, rejected tools
having no result, `"undefined"` status codes) were encoded before any code existed.

**Step-gate workflow.** Work proceeded one roadmap step at a time: restate
acceptance criteria → implement → run tests + ruff + mypy → verify each criterion
by execution with pasted evidence → commit. Early steps were human-reviewed and
approved; the reviewer later delegated approval to the agent to keep momentum,
while the same verify-by-execution discipline continued.

**Why no subagents / MCP servers.** The work is a single coherent build with tight
data-contract coupling (the skill's schema threads through parser → loader → API →
charts). A shared main context preserved that contract better than fanning work out
to isolated subagents, which would re-derive the same dataset knowledge from cold.
The dataset is local files, so a custom MCP server added no capability over the
committed skill + DuckDB. Both remain natural extensions (e.g. a subagent per
persona view, or an MCP server exposing saved queries) if the project grew.

**Honest limitations.** Cold no-cache Docker builds are dominated by ML wheel
installs (~a couple of minutes); the bundled sample keeps ingest fast. The forecast
band is a residual-std normal approximation (Holt-Winters has no native intervals).
The live "anomaly" flag in the stream is a lightweight cost threshold, distinct
from the batch IsolationForest detector. Backtest MAPE on the reference series is
~11%, reported in the UI tooltip.

---

## Step 6.2 / 6.3 — Documentation & presentation

**Built:** the full README (quick-start, dashboards table, findings, layout, agent
setup), `docs/ARCHITECTURE.md`, the ADR index, AI_USAGE finalization, and
`docs/PRESENTATION.md` (12-slide deck: problem → data → architecture → agent setup
with a before/after → pipeline → API → dashboards → findings → ML → live demo
script → what I'd do differently → run). No code changes.
