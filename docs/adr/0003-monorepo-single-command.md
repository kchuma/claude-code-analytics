# ADR-0003: Monorepo orchestrated by Docker Compose (single-command start)

- **Status:** accepted
- **Date:** 2026-07-13
- **Deciders:** project author

## Context

The assignment requires the solution to start from a single documented command.
The system spans a Python backend, a React frontend, a data generator, and
(optionally) a streaming broker + replayer. These pieces share configuration
(ports, data paths, Kafka bootstrap) and must be versioned and reproduced
together from a clean clone.

## Options considered

1. **Single monorepo + Docker Compose** — one repository, one `docker compose up`,
   with a thin Makefile/`run.sh` wrapping `generate-data`, `up`, `up-live`, `test`.
   Compose is the integration contract; shared `.env` drives all services.
2. **Polyrepo** — separate repos per component. Cleaner boundaries but painful to
   run and review as one deliverable; cross-cutting changes span repos.
3. **Scripts without containers** — a shell script starting local processes. Fewer
   moving parts but not reproducible across machines (host Python/Node/Redpanda).

## Decision

Use a **single monorepo orchestrated by Docker Compose**. The backend container
auto-runs schema init + batch ingest; the frontend is built and served static; the
replayer is opt-in via a `live` compose profile. A Makefile/`run.sh` documents the
handful of commands.

## Consequences

- Positive: one clone and one command to run; shared env/config; atomic changes
  across backend/frontend; straightforward reproduction and review.
- Negative / trade-offs: components are coupled in one versioning unit; Compose
  becomes the source of truth for how services wire together.
- Follow-ups: step 6.1 must prove a clean-clone → dashboard-with-data run in
  ~3 minutes, performed twice.
