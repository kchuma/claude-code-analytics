"""DevEx persona endpoints: tool funnel, reliability, activity (roadmap step 2.2)."""

from __future__ import annotations

import duckdb
from fastapi import APIRouter, Depends

from app.api.deps import get_connection
from app.api.filters import Filters, get_filters, where_and_join
from app.api.schemas import (
    DepthBin,
    HeatmapCell,
    PromptLength,
    RejectionSourceRow,
    SessionDepth,
    ToolFunnelRow,
    ToolSuccessRow,
)

router = APIRouter(prefix="/devex", tags=["devex"])


@router.get("/tool-funnel", response_model=list[ToolFunnelRow])
def tool_funnel(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[ToolFunnelRow]:
    """decided → accepted → succeeded per tool. Respects Trap 3 (rejected tools
    have no tool_result), so the three counts come from independent aggregates."""
    dj, dw, dp = where_and_join(filters, "d")
    decided = con.execute(
        f"SELECT d.tool_name, COUNT(*), COUNT(*) FILTER (WHERE d.decision = 'accept') "
        f"FROM tool_decisions d{dj}{dw} GROUP BY d.tool_name",
        dp,
    ).fetchall()

    rj, rw, rp = where_and_join(filters, "tr")
    succeeded = dict(
        con.execute(
            f"SELECT tr.tool_name, COUNT(*) FILTER (WHERE tr.success) "
            f"FROM tool_results tr{rj}{rw} GROUP BY tr.tool_name",
            rp,
        ).fetchall()
    )

    rows = [
        ToolFunnelRow(
            tool_name=str(name),
            decided=int(dec),
            accepted=int(acc),
            succeeded=int(succeeded.get(name, 0)),
        )
        for name, dec, acc in decided
    ]
    rows.sort(key=lambda r: r.decided, reverse=True)
    return rows


@router.get("/tool-success", response_model=list[ToolSuccessRow])
def tool_success(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[ToolSuccessRow]:
    join, where, params = where_and_join(filters, "tr")
    rows = con.execute(
        f"SELECT tr.tool_name, COUNT(*), AVG(CASE WHEN tr.success THEN 1.0 ELSE 0 END), "
        f"quantile_cont(tr.duration_ms, [0.5, 0.9, 0.99]) "
        f"FROM tool_results tr{join}{where} GROUP BY tr.tool_name ORDER BY COUNT(*) DESC",
        params,
    ).fetchall()
    out: list[ToolSuccessRow] = []
    for name, n, rate, pcts in rows:
        p = pcts or [0.0, 0.0, 0.0]
        out.append(
            ToolSuccessRow(
                tool_name=str(name), results=int(n), success_rate=float(rate),
                p50_ms=float(p[0]), p90_ms=float(p[1]), p99_ms=float(p[2]),
            )
        )
    return out


@router.get("/rejection-sources", response_model=list[RejectionSourceRow])
def rejection_sources(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[RejectionSourceRow]:
    join, where, params = where_and_join(filters, "d")
    rows = con.execute(
        f"SELECT d.source, COUNT(*) FROM tool_decisions d{join}{where} "
        f"GROUP BY d.source ORDER BY 2 DESC",
        params,
    ).fetchall()
    return [RejectionSourceRow(source=str(r[0]), count=int(r[1])) for r in rows]


@router.get("/session-depth", response_model=SessionDepth)
def session_depth(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> SessionDepth:
    join, where, params = where_and_join(filters, "u")
    cte = f"WITH t AS (SELECT u.session_id, COUNT(*) AS turns FROM user_prompts u{join}{where} " \
          f"GROUP BY u.session_id)"
    hist = con.execute(
        f"{cte} SELECT turns, COUNT(*) FROM t GROUP BY turns ORDER BY turns", params
    ).fetchall()
    stats = con.execute(
        f"{cte} SELECT quantile_cont(turns, [0.5, 0.9, 0.99]), COALESCE(MAX(turns), 0) FROM t",
        params,
    ).fetchone()
    p = (stats[0] if stats and stats[0] else [0.0, 0.0, 0.0])
    return SessionDepth(
        p50=float(p[0]), p90=float(p[1]), p99=float(p[2]),
        max=int(stats[1]) if stats else 0,
        histogram=[DepthBin(turns=int(t), sessions=int(n)) for t, n in hist],
    )


@router.get("/prompt-length", response_model=PromptLength)
def prompt_length(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> PromptLength:
    join, where, params = where_and_join(filters, "u")
    row = con.execute(
        f"SELECT COUNT(*), quantile_cont(prompt_length, [0.5, 0.9, 0.99]), "
        f"COALESCE(MIN(prompt_length), 0), COALESCE(MAX(prompt_length), 0) "
        f"FROM user_prompts u{join}{where}",
        params,
    ).fetchone()
    p = (row[1] if row and row[1] else [0.0, 0.0, 0.0])
    return PromptLength(
        count=int(row[0]) if row else 0,
        p50=float(p[0]), p90=float(p[1]), p99=float(p[2]),
        min=int(row[2]) if row else 0, max=int(row[3]) if row else 0,
    )


@router.get("/activity-heatmap", response_model=list[HeatmapCell])
def activity_heatmap(
    filters: Filters = Depends(get_filters),
    con: duckdb.DuckDBPyConnection = Depends(get_connection),
) -> list[HeatmapCell]:
    join, where, params = where_and_join(filters, "u")
    rows = con.execute(
        f"SELECT dayofweek(u.ts) AS dow, hour(u.ts) AS hr, COUNT(*) "
        f"FROM user_prompts u{join}{where} GROUP BY dow, hr ORDER BY dow, hr",
        params,
    ).fetchall()
    return [HeatmapCell(dow=int(r[0]), hour=int(r[1]), prompts=int(r[2])) for r in rows]
