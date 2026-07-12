# ADR-0001: DuckDB as the embedded OLAP store

- **Status:** accepted
- **Date:** 2026-07-13
- **Deciders:** project author

## Context

The dataset is ~450k events (~521 MB of nested JSONL) plus a small employee
dimension. Every product question is a read-heavy analytical aggregation:
group-bys by model/practice/level, percentiles of duration and prompt length,
daily time-series, funnels. The solution must start with a single command and
reproduce from a clean clone, so a heavyweight database server is friction. Writes
are low-frequency (batch ingest + a streaming consumer); concurrency is not a
requirement.

## Options considered

1. **DuckDB (embedded columnar OLAP)** — in-process, zero-server, columnar
   execution, native JSON (`read_json_auto`, `unnest`) and CSV/Parquet readers,
   single-file database. Con: single-writer; not built for high-concurrency OLTP.
2. **PostgreSQL** — mature, ubiquitous, but row-oriented (slower on wide
   aggregations), needs a server container and tuning, and JSON nesting must be
   unpacked manually. Heavier for a single-command demo.
3. **MongoDB** — natural fit for nested documents, but weak/awkward for the SQL
   analytical aggregations and percentiles that dominate this workload; another
   server to run.
4. **ClickHouse** — excellent columnar OLAP, but operationally heavy for a laptop
   demo and overkill at this data size.

## Decision

Use **DuckDB**. It gives columnar analytical speed with **no server to run**, parses
the three-layer telemetry JSON natively, and stores everything in one file — which
directly serves the single-command / reproducibility requirements.

## Consequences

- Positive: fast group-bys and percentiles; native parsing of the nested JSONL;
  trivial embedding inside FastAPI; single-file DB is easy to reset and ship.
- Negative / trade-offs: **single-writer constraint** — all writes must be
  serialized through one process. Not suitable for high-concurrency OLTP; scaling
  past a single node would require rearchitecting.
- Follow-ups: the single-writer constraint shapes ADR-0004 (streaming consumer
  runs inside FastAPI) and ADR-0005 (one ingestion module for both paths).
