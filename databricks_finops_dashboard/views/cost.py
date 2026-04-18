"""Build cost and budget rows from SQL results."""

from __future__ import annotations

from ..filters import build_tag_filter, build_workspace_filter, group_by_substitutions
from ..queries.loader import render_query
from ..sql_exec import SqlExecutor
from ..types import BudgetRow, CostRow

# Reserved output columns — everything else in the row is a grouping dimension.
_COST_COLS = {"current_cost", "previous_cost"}


def _to_float(v: object) -> float | None:
    if v is None or v == "":
        return None
    return float(v)  # type: ignore[arg-type]


def _pct_change(curr: float, prev: float | None) -> float | None:
    if prev is None or prev == 0:
        return None
    return (curr - prev) / prev * 100


def build_cost_rows(
    execu: SqlExecutor,
    *,
    price_table: str,
    curr_start: str,
    curr_end: str,
    prev_start: str,
    prev_end: str,
    start_date: str,
    end_date: str,
    group_by: str | None,
    workspace_ids: list[str] | None,
    tag_filters: dict[str, str] | None,
) -> list[CostRow]:
    ws_frag, ws_binds = build_workspace_filter(workspace_ids)
    tag_frag, tag_binds = build_tag_filter(tag_filters)
    group_subs = group_by_substitutions(group_by)

    sql = render_query(
        "cost_summary",
        {
            "price_table": price_table,
            "workspace_filter": ws_frag,
            "tag_filter": tag_frag,
            **group_subs,
        },
    )
    params = {
        "start_date": start_date,
        "end_date": end_date,
        "curr_start": curr_start,
        "curr_end": curr_end,
        "prev_start": prev_start,
        "prev_end": prev_end,
        **ws_binds,
        **tag_binds,
    }
    raw = execu.query(sql, params=params)

    ws_sql = render_query("workspaces_lookup", {})
    ws_rows = execu.query(ws_sql, params={})
    name_by_id = {str(r["workspace_id"]): r.get("workspace_name") for r in ws_rows}

    out: list[CostRow] = []
    for r in raw:
        dims = {k: str(v) for k, v in r.items() if k not in _COST_COLS and v is not None}
        curr = _to_float(r.get("current_cost")) or 0.0
        prev = _to_float(r.get("previous_cost"))
        display = name_by_id.get(dims["workspace_id"]) if "workspace_id" in dims else None
        out.append(
            CostRow(
                dimensions=dims,
                display_name=display,
                current_cost=curr,
                previous_cost=prev if prev is not None else 0.0,
                pct_change=_pct_change(curr, prev),
            )
        )
    return out


def build_budget_rows(
    execu: SqlExecutor,
    *,
    price_table: str,
    start_date: str,
    end_date: str,
    workspace_ids: list[str] | None,
    tag_filters: dict[str, str] | None,
) -> list[BudgetRow]:
    ws_frag, ws_binds = build_workspace_filter(workspace_ids)
    tag_frag, tag_binds = build_tag_filter(tag_filters)
    sql = render_query(
        "budget_status",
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
    out: list[BudgetRow] = []
    for r in raw:
        out.append(
            BudgetRow(
                policy_id=str(r["policy_id"]),
                period_cost=_to_float(r.get("period_cost")) or 0.0,
            )
        )
    return out
