# Claude Code Usage Analytics — Presentation

A ~10-minute walkthrough. Each `---` is a slide.

---

## 1 · Problem

Anthropic has raw **Claude Code telemetry** — every API call, tool decision,
error, and prompt — as messy nested logs. Nobody can answer simple questions:
*What are we spending, on which models? Which teams adopt it? Which tools are
reliable? Is anything anomalous?*

**Goal:** an end-to-end platform — ingest → store → analyze → visualize — with ML
and a live path, built by a tuned AI agent.

---

## 2 · The data, and why it's hard

- **454,428 events** in **521 MB** of JSONL (100 engineers, 60 days) + an employee
  directory.
- **Three-layer nesting:** each line is a *batch* → `logEvents[]` → `message` is a
  **JSON string** → parse again for the real event. Two `json.loads` deep.
- **Eight traps**, e.g. every number is a *string* (`"cost_usd":"0.07"`); the real
  email is in `attributes`, not the always-empty `resource` one; rejected tools
  have **no** result; `status_code` can be the literal `"undefined"`.

Getting these wrong silently corrupts every metric — so they were encoded up front.

---

## 3 · Architecture

```
replayer → Redpanda ─┐         ┌ batch CLI
                     ▼         ▼
        one shared ingestion core
   (parse 3 layers → validate/cast → idempotent upsert on log id)
                     ▼
                  DuckDB ──▶ FastAPI /api/v1 (+ in-process consumer, SSE) ──▶ React SPA
```

- **DuckDB** — embedded columnar OLAP, no server (ADR-0001).
- **One ingestion core, two entrypoints** — batch and stream are identical by
  construction (ADR-0005).
- **Single writer** — idempotent on `logEvents[].id`.

---

## 4 · Agent setup & how it was tuned  ⭐

Committed under `.claude/`:
- **`CLAUDE.md`** — fixed stack + invariants (single-writer, idempotency, no secrets).
- **`telemetry-dataset` skill** — schema, the three-layer nesting, all eight traps,
  canonical SQL.
- **`/next-step` + `/review-step`** — a step-gated build→verify→review loop.
- **Hooks** — protect the raw dataset from edits; lint changed files.

**Before → after (concrete):** without the skill, a naïve `SUM(cost_usd)` over raw
attributes fails — they're strings — and joins on `resource["user.email"]` return
nothing. With Trap 1 + Trap 2 in the skill, the agent cast at ingestion and joined
on `attributes["user.email"]` **on the first try**; the loaded totals matched the
generator to the cent ($6001.43).

---

## 5 · Data pipeline (and a real blocker)

- Parser skips malformed input (logged + counted), never crashes.
- Pydantic models cast strings → typed columns; fact tables are clean.
- **Blocker:** the first full load took **16 minutes** (row-by-row `ON CONFLICT`).
  Rewrote to a **set-based anti-join** load → **11.6 s** (~85×), same idempotency.
- A 12-check data-quality report proves the ingest is faithful (model mix,
  rejection ~2%, Bash success ~93%, business-hours ~81%…).

---

## 6 · Analytics API & personas

- FastAPI `/api/v1`, typed Pydantic responses, OpenAPI docs, one shared filter
  layer (`from/to/practice/level/location/model`).
- Endpoints for **Manager**, **FinOps**, **DevEx**, plus advanced stats
  (histograms, Spearman correlation, weekly seasonality), ML, and forecast.
- Every metric cross-checked against hand-written SQL in tests.

---

## 7 · Dashboards

Four persona views (React + MUI + ECharts), each with an auto-computed **Key
Insights** panel and global filters:
- **Manager** — adoption, active users, editor share.
- **FinOps** — cost by model/practice, top spenders, cache savings, **forecast**,
  **anomalies**.
- **DevEx** — tool funnel, success bars, duration percentiles (log), weekday×hour
  heatmap, histograms.
- **Live** — streaming SSE view.

---

## 8 · Key findings

- **Opus ≈ 71% of spend**, but **Haiku has the most requests / least cost** →
  routing opportunity.
- **Cache reads ≈ 99% of Opus input** → large effective-cost savings.
- **Bash is the least reliable tool** (~93% vs ~99%).
- Work concentrates in **09–17 UTC**.
- **Seniority does not predict spend** (Spearman ≈ −0.15, p ≈ 0.13) — usage is
  about the task, not the level.

---

## 9 · ML results

- **Anomaly detection** — IsolationForest + robust z-score per user-day;
  deterministic; flags **299** user-days; top ones are unmistakable (351 requests
  at **+15σ**) with plain-language reasons.
- **Cost forecast** — Holt-Winters, 14-day horizon + 95% band; **backtest MAPE
  ≈ 11%** (shown honestly in the UI tooltip).

---

## 10 · Streaming — live demo script

```bash
make up-live        # Redpanda + replayer + API(consumer) + SPA
```
Open the **Live** tab and narrate:
1. events/min sparkline ticks up; running cost climbs; model-mix donut fills.
2. `docker stop telemetry-redpanda` → API stays up (degrades gracefully).
3. restart → consumption **resumes**.

Proven: a full streaming replay reproduces the batch totals **exactly** (118,014
requests, $6001.43); replaying duplicates changes nothing (idempotent).

---

## 11 · What I'd do differently

- Persist the DuckDB file in a named volume so restarts skip re-ingest.
- Real prediction intervals for the forecast (ETS/Bayesian) instead of a
  residual-std band.
- Incremental/streaming anomaly scoring in the Live view (not just a threshold).
- Trim the backend image (split ML deps) to speed cold Docker builds.
- Add auth + per-user drill-down pages.

---

## 12 · Run it

```bash
docker compose up --build          # dashboards → :5173, API → :8000/docs
make generate-data && make up      # full dataset
make up-live                       # streaming demo
make test                          # 80 backend + 5 frontend tests
```

Everything — pipeline, API, dashboards, ML, streaming, tests, docs — was produced
with the committed Claude Code agent setup. **Thank you.**
