# ADR-0005: One ingestion module, two entrypoints (batch + stream)

- **Status:** accepted
- **Date:** 2026-07-13
- **Deciders:** project author

## Context

Two paths must ingest the same telemetry: the batch CLI (reading the JSONL file)
and the Redpanda consumer (reading layer-3 events). Both must apply identical
parsing of the three-layer nesting, the same string→type casts and validation, the
same handling of the dataset's traps (literal `"undefined"` status codes, nullable
`tool_result_size_bytes`, rejected tools having no `tool_result`), and the same
idempotency on `logEvents[].id`. Duplicating this logic across two code paths would
inevitably drift and break the guarantee that streaming and batch produce identical
results.

## Options considered

1. **One shared ingestion module, two thin entrypoints** — a transport-agnostic
   core (`parse → validate(Pydantic) → cast → upsert`) that takes already-decoded
   events; a batch CLI and a Kafka consumer are thin adapters that feed it. Both
   dedup on `log_event_id` and write through the single DuckDB writer.
2. **Separate parsers per path** — a batch parser and a stream parser. Less
   indirection initially, but two places to keep in sync; a fix in one silently
   diverges from the other.

## Decision

Implement **one shared ingestion module** with **two thin entrypoints**. The core
is transport-agnostic (it receives parsed events, not files or Kafka messages), so
the CLI and consumer differ only in how they obtain raw records.

## Consequences

- Positive: identical semantics across batch and stream by construction; a single
  home for casts, trap handling, and the idempotency key; the idempotency proof
  written once applies to both paths.
- Negative / trade-offs: the core must stay transport-agnostic, so entrypoints own
  I/O concerns (file reading, Kafka offsets) and pass normalized inputs in.
- Follow-ups: realizes the DuckDB single-writer requirement from ADR-0001/0004 —
  both entrypoints call the same writer inside the FastAPI process. Enforced by
  CLAUDE.md rule 5 and tested at steps 1.2 and 5.2.
