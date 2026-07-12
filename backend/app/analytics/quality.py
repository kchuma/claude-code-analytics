"""Data-quality / faithfulness report (roadmap step 1.3).

Runs distribution checks against the ingested DuckDB tables and compares them to
the expected distributions the generator was built from (skill Section 8). Each
check has a tolerance band; the report passes when every check is inside its band.
The same report is exposed via the API later (step 2.1).

Expected reference values (skill Section 8):
  - model request share ≈ haiku 39%, opus-4-6 22%, opus-4-5 20%, sonnet-4-5 17%,
    sonnet-4-6 2%
  - tool volume dominated by Read (~30%) and Bash (~28%) of decisions
  - Read success ≈ 98.6%, Bash success ≈ 93.3% (lowest)
  - decision rejection rate ≈ 2%; api_error frequency ≈ 1.2% of requests
  - ~70%+ of sessions start 09:00–17:59 UTC
  - all timestamps within [2025-12-03, 2026-02-01] for the 60-day reference set
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import duckdb

HAIKU = "claude-haiku-4-5-20251001"
SONNET_46 = "claude-sonnet-4-6"

# Reference dataset time bounds (generator ends 2026-02-01 UTC, --days 60).
REF_START = datetime(2025, 12, 3)
REF_END = datetime(2026, 2, 1)


@dataclass
class Check:
    """One named metric with an inclusive tolerance band."""

    name: str
    value: float
    lo: float
    hi: float
    detail: str = ""

    @property
    def passed(self) -> bool:
        return self.lo <= self.value <= self.hi


@dataclass
class QualityReport:
    checks: list[Check] = field(default_factory=list)
    model_share: dict[str, float] = field(default_factory=dict)
    tool_volume: list[tuple[str, int, float]] = field(default_factory=list)
    ts_min: datetime | None = None
    ts_max: datetime | None = None

    @property
    def all_passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def to_dict(self) -> dict[str, Any]:
        return {
            "all_passed": self.all_passed,
            "checks": [
                {"name": c.name, "value": c.value, "lo": c.lo, "hi": c.hi,
                 "passed": c.passed, "detail": c.detail}
                for c in self.checks
            ],
            "model_share": self.model_share,
            "tool_volume": [
                {"tool": t, "count": n, "share": s} for t, n, s in self.tool_volume
            ],
            "ts_min": self.ts_min.isoformat() if self.ts_min else None,
            "ts_max": self.ts_max.isoformat() if self.ts_max else None,
        }

    def format_text(self) -> str:
        lines = [f"Data-quality report — {'PASS' if self.all_passed else 'FAIL'}", ""]
        for c in self.checks:
            mark = "ok " if c.passed else "XX "
            lines.append(f"  [{mark}] {c.name:<22} {c.value:>8.4f}  band [{c.lo}, {c.hi}]"
                         + (f"  {c.detail}" if c.detail else ""))
        lines.append("")
        lines.append(f"  timestamps: {self.ts_min} .. {self.ts_max}")
        return "\n".join(lines)


def _scalar(con: duckdb.DuckDBPyConnection, sql: str) -> float:
    row = con.execute(sql).fetchone()
    return float(row[0]) if row and row[0] is not None else 0.0


def run_quality_report(con: duckdb.DuckDBPyConnection) -> QualityReport:
    """Compute all distribution checks against the ingested tables."""
    report = QualityReport()

    # Model request share.
    report.model_share = {
        str(model): float(share)
        for model, share in con.execute(
            "SELECT model, COUNT(*) * 1.0 / SUM(COUNT(*)) OVER () AS share "
            "FROM api_requests GROUP BY model"
        ).fetchall()
    }

    # Tool volume ranking (share of decisions).
    report.tool_volume = [
        (str(tool), int(n), float(share))
        for tool, n, share in con.execute(
            "SELECT tool_name, COUNT(*) AS n, "
            "COUNT(*) * 1.0 / SUM(COUNT(*)) OVER () AS share "
            "FROM tool_decisions GROUP BY tool_name ORDER BY n DESC"
        ).fetchall()
    ]
    tool_share = {t: s for t, _, s in report.tool_volume}

    # Timestamp bounds.
    bounds = con.execute("SELECT MIN(ts), MAX(ts) FROM api_requests").fetchone()
    report.ts_min = bounds[0] if bounds else None
    report.ts_max = bounds[1] if bounds else None
    ts_in_bounds = float(
        bool(report.ts_min and report.ts_max
             and report.ts_min >= REF_START and report.ts_max <= REF_END)
    )

    rejection = _scalar(
        con, "SELECT AVG(CASE WHEN decision = 'reject' THEN 1.0 ELSE 0 END) FROM tool_decisions"
    )
    bash_success = _scalar(
        con, "SELECT AVG(CASE WHEN success THEN 1.0 ELSE 0 END) "
        "FROM tool_results WHERE tool_name = 'Bash'"
    )
    read_success = _scalar(
        con, "SELECT AVG(CASE WHEN success THEN 1.0 ELSE 0 END) "
        "FROM tool_results WHERE tool_name = 'Read'"
    )
    error_rate = _scalar(
        con, "SELECT (SELECT COUNT(*) FROM api_errors) * 1.0 "
        "/ NULLIF((SELECT COUNT(*) FROM api_requests), 0)"
    )
    business_hours = _scalar(
        con,
        "WITH starts AS (SELECT session_id, MIN(ts) AS s FROM user_prompts GROUP BY session_id) "
        "SELECT AVG(CASE WHEN hour(s) BETWEEN 9 AND 17 THEN 1.0 ELSE 0 END) FROM starts",
    )
    null_email = _scalar(
        con, "SELECT COUNT(*) FROM api_requests WHERE user_email IS NULL OR user_email = ''"
    )
    result_size_null = _scalar(
        con, "SELECT AVG(CASE WHEN result_size_bytes IS NULL THEN 1.0 ELSE 0 END) FROM tool_results"
    )

    report.checks = [
        Check("model_share_haiku", report.model_share.get(HAIKU, 0.0), 0.36, 0.42),
        Check("model_share_sonnet46", report.model_share.get(SONNET_46, 0.0), 0.01, 0.035),
        Check("tool_share_read", tool_share.get("Read", 0.0), 0.26, 0.34),
        Check("tool_share_bash", tool_share.get("Bash", 0.0), 0.24, 0.32),
        Check("rejection_rate", rejection, 0.01, 0.035),
        Check("bash_success_rate", bash_success, 0.90, 0.96),
        Check("read_success_rate", read_success, 0.97, 1.0),
        Check("api_error_rate", error_rate, 0.006, 0.02),
        Check("business_hours_share", business_hours, 0.65, 0.90),
        Check("result_size_null_share", result_size_null, 0.60, 0.80),
        Check("ts_within_bounds", ts_in_bounds, 1.0, 1.0,
              detail=f"{report.ts_min} .. {report.ts_max}"),
        Check("null_user_email_count", null_email, 0.0, 0.0),
    ]
    return report


def main() -> int:
    import argparse

    from app.config import get_settings
    from app.db import connect

    parser = argparse.ArgumentParser(description="Run the telemetry data-quality report")
    parser.add_argument("--db", default=get_settings().duckdb_path, help="DuckDB file path")
    args = parser.parse_args()

    con = connect(args.db, read_only=True)
    try:
        report = run_quality_report(con)
    finally:
        con.close()
    print(report.format_text())
    return 0 if report.all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
