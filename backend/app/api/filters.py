"""Global filter params shared by every analytics endpoint.

`from`/`to` bound the timestamp; `practice`/`level`/`location` require a join to
the employee dimension (on the real attributes email — Trap 2); `model` applies
only to tables that carry a model column. `where_and_join` builds the JOIN/WHERE
fragments and the positional parameter list uniformly so no endpoint hand-rolls
filtering.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from fastapi import Query


@dataclass
class Filters:
    date_from: date | None = None
    date_to: date | None = None
    practice: str | None = None
    level: str | None = None
    location: str | None = None
    model: str | None = None


def get_filters(
    date_from: date | None = Query(None, alias="from", description="Inclusive start date (UTC)"),
    date_to: date | None = Query(None, alias="to", description="Inclusive end date (UTC)"),
    practice: str | None = Query(None),
    level: str | None = Query(None),
    location: str | None = Query(None),
    model: str | None = Query(None),
) -> Filters:
    """FastAPI dependency. Invalid dates yield 422 automatically (date typing)."""
    return Filters(date_from, date_to, practice, level, location, model)


def where_and_join(
    filters: Filters, alias: str, *, has_model: bool = False, need_employee_join: bool = False
) -> tuple[str, str, list[Any]]:
    """Return (join_sql, where_sql, params) for a fact table aliased as `alias`.

    `need_employee_join` forces the employee join even when no employee filter is
    set — used when an endpoint GROUPs BY an employee attribute.
    """
    joins: list[str] = []
    clauses: list[str] = []
    params: list[Any] = []

    if filters.date_from is not None:
        clauses.append(f"{alias}.ts >= ?")
        params.append(datetime.combine(filters.date_from, time.min))
    if filters.date_to is not None:
        # inclusive end: strictly-before the following midnight
        clauses.append(f"{alias}.ts < ?")
        params.append(datetime.combine(filters.date_to + timedelta(days=1), time.min))

    if filters.practice or filters.level or filters.location or need_employee_join:
        joins.append(f"JOIN employees emp ON emp.email = {alias}.user_email")
        for column, value in (
            ("practice", filters.practice),
            ("level", filters.level),
            ("location", filters.location),
        ):
            if value:
                clauses.append(f"emp.{column} = ?")
                params.append(value)

    if has_model and filters.model:
        clauses.append(f"{alias}.model = ?")
        params.append(filters.model)

    join_sql = (" " + " ".join(joins)) if joins else ""
    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return join_sql, where_sql, params
