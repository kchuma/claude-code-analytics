# Architecture Decision Records

Each ADR captures one significant decision: context, options, decision,
consequences. All are **accepted**.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-duckdb-embedded-olap.md) | DuckDB as the embedded OLAP store (vs Postgres/Mongo/ClickHouse) | accepted |
| [0002](0002-no-deep-learning.md) | Classical ML/stats only — no deep-learning frameworks | accepted |
| [0003](0003-monorepo-single-command.md) | Monorepo orchestrated by Docker Compose (single-command start) | accepted |
| [0004](0004-redpanda-streaming.md) | Redpanda for the streaming path (vs HTTP+SSE-only) | accepted |
| [0005](0005-one-ingestion-module-two-entrypoints.md) | One ingestion module, two entrypoints (batch + stream) | accepted |
| [0006](0006-isolationforest.md) | IsolationForest + robust z-score for anomaly detection | accepted |

`0000-template.md` is the template for new records.
