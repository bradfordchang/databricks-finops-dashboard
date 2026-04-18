"""Build 6-month trend points from SQL results."""

from __future__ import annotations

from datetime import date, datetime

from ..filters import build_tag_filter, build_workspace_filter
from ..queries.loader import render_query
from ..sql_exec import SqlExecutor
from ..types import TrendPoint


def _format_month(val: object) -> str:
    if isinstance(val, date | datetime):
        return val.strftime("%b %Y")
    s = str(val)
    # Accept "2025-11-01" or "2025-11-01 00:00:00"
    return datetime.fromisoformat(s[:10]).strftime("%b %Y")


def build_trend_points(
    execu: SqlExecutor,
    *,
    price_table: str,
    start_date: str,
    end_date: str,
    workspace_ids: list[str] | None,
    tag_filters: dict[str, str] | None,
) -> list[TrendPoint]:
    ws_frag, ws_binds = build_workspace_filter(workspace_ids)
    tag_frag, tag_binds = build_tag_filter(tag_filters)
    sql = render_query(
        "trend_monthly",
        {
            "price_table": price_table,
            "workspace_filter": ws_frag,
            "tag_filter": tag_frag,
        },
    )
    raw = execu.query(
        sql,
        params={
            "start_date": start_date,
            "end_date": end_date,
            **ws_binds,
            **tag_binds,
        },
    )
    return [
        TrendPoint(
            month=_format_month(r["month"]),
            cost=float(r["monthly_cost"] or 0),
        )
        for r in raw
    ]
