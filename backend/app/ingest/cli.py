"""Batch ingest CLI (ADR-0005 batch entrypoint).

    uv run python -m app.ingest.cli --file <telemetry.jsonl> --employees <employees.csv>

Initializes the schema, loads the employee dimension, streams the JSONL through
the shared parser/validator, loads it idempotently into DuckDB, and prints
per-table row counts plus skip statistics.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Iterator

from app.config import get_settings
from app.db import connect
from app.ingest.loader import load_employees, load_events, table_counts, total_cost
from app.ingest.parser import IngestStats, parse_batch_lines
from app.ingest.schema import init_schema

logger = logging.getLogger(__name__)


def _read_lines(path: str) -> Iterator[str]:
    with open(path) as f:
        yield from f


def run(file: str, employees: str | None, db_path: str) -> int:
    con = connect(db_path)
    try:
        init_schema(con)

        if employees:
            emp_rows = load_employees(con, employees)
            print(f"Loaded {emp_rows} employee rows from {employees}")

        stats = IngestStats()
        attempted = load_events(con, parse_batch_lines(_read_lines(file), stats))

        print(f"\nIngested from {file}")
        print(f"  {stats.summary()}")
        print(f"  rows attempted (parsed): {attempted}")

        print("\nRow counts (post-load):")
        for table, count in table_counts(con).items():
            print(f"  {table:<15} {count}")
        print(f"\nSUM(cost_usd) = {total_cost(con):.2f}")
        return 0
    finally:
        con.close()


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Batch-ingest Claude Code telemetry into DuckDB")
    parser.add_argument("--file", required=True, help="Path to telemetry_logs.jsonl")
    parser.add_argument("--employees", help="Path to employees.csv (optional)")
    parser.add_argument("--db", default=settings.duckdb_path, help="DuckDB file path")
    args = parser.parse_args()
    return run(args.file, args.employees, args.db)


if __name__ == "__main__":
    raise SystemExit(main())
