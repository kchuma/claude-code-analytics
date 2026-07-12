# ADR-0004: Redpanda for the streaming path (vs HTTP+SSE-only)

- **Status:** accepted
- **Date:** 2026-07-13
- **Deciders:** project author

## Context

The optional real-time enhancement should demonstrate a genuine streaming
ingestion pipeline, not a cosmetic ticker. The event source, however, is a static
JSONL file, so "live" data must be simulated by replaying it. Whatever we choose
must coexist with DuckDB's single-writer constraint (ADR-0001).

## Options considered

1. **Redpanda (Kafka API) + replayer + in-process consumer** — a real broker
   (single binary, no ZooKeeper). A replayer flattens the JSONL to layer-3 events
   and publishes to topic `telemetry.events`, keyed by `logEvents[].id`,
   time-compressed. A consumer inside FastAPI ingests them; SSE pushes rolling
   aggregates to the browser. The source is simulated; the pipeline is real.
2. **HTTP + SSE only** — a backend timer emits fabricated updates over SSE with no
   broker. Simple, but demonstrates none of the real streaming concerns
   (partitioning, keyed idempotency, replay, backpressure, consumer offsets).
3. **Full Apache Kafka** — the same semantics as Redpanda but operationally heavy
   (JVM, ZooKeeper/KRaft) for a laptop demo.

## Decision

Use **Redpanda** as a real Kafka-compatible broker, with a replayer service and a
consumer that runs **inside the FastAPI process**. SSE is used only for the final
browser push of aggregates, on top of the real broker — not as a substitute for it.

## Consequences

- Positive: demonstrates real streaming ingestion — keyed messages, idempotent
  consumption, replay, graceful degradation — using the industry-standard Kafka
  API; lightweight enough for Compose.
- Negative / trade-offs: one more service in Compose. **DuckDB single-writer
  consequence:** the consumer must NOT open its own DB connection — it writes
  through the same FastAPI process and the same ingestion module as batch
  (see ADR-0005). When the broker is down, the API must still serve batch data
  and retry with backoff.
- Follow-ups: step 5.2's idempotency test (replay the whole topic twice → row
  counts unchanged) is the acceptance proof for this decision.
