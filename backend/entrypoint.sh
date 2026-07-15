#!/bin/sh
# Backend container startup: initialise + batch-ingest into DuckDB (once), run
# anomaly detection, then serve the API. Uses the mounted dataset if present,
# otherwise the small sample bundled in the image.
set -e

DB="${DUCKDB_PATH:-/app/data/telemetry.duckdb}"
DATA_DIR="${DATA_DIR:-/app/data/output}"

if [ ! -f "$DATA_DIR/telemetry_logs.jsonl" ]; then
  echo "No dataset at $DATA_DIR — falling back to the bundled sample."
  DATA_DIR=/app/data/sample
fi

if [ ! -f "$DB" ]; then
  echo "Ingesting $DATA_DIR into $DB ..."
  python -m app.ingest.cli \
    --file "$DATA_DIR/telemetry_logs.jsonl" \
    --employees "$DATA_DIR/employees.csv" \
    --db "$DB"
  echo "Running anomaly detection ..."
  python -m app.analytics.anomaly --db "$DB" || echo "anomaly detection skipped"
else
  echo "DuckDB already present at $DB — skipping ingest."
fi

exec uvicorn app.main:app --host 0.0.0.0 --port 8000
