"""Data-fetch layer for the TUI.

Wraps the existing `build_cost_rows` path so the Textual app can swap between
live Databricks queries and the bundled JSON fixture when offline (or when the
warehouse is unreachable).

All fields here are JSON-serializable primitives so the UI layer never touches
SDK objects.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal

from ..filters import build_tag_filter, build_workspace_filter, group_by_substitutions
from ..pricing import resolve_pricing_source
from ..queries.loader import render_query
from ..sql_exec import SqlExecutor
from ..windows import derive_windows

GroupBy = Literal["product", "workspace", "sku"]
TimeRange = Literal[7, 30, 90]

GROUP_BY_CYCLE: tuple[GroupBy, ...] = ("product", "workspace", "sku")
TIME_RANGE_CYCLE: tuple[TimeRange, ...] = (7, 30, 90)


# Fixture location relative to the repo root (tests/fixtures/bakeoff_cost_rows.json).
# The TUI package lives at databricks_finops_dashboard/tui/ so we go up twice.
FIXTURE_PATH = (
    Path(__file__).resolve().parent.parent.parent / "tests" / "fixtures" / "bakeoff_cost_rows.json"
)


@dataclass
class CostRow:
    """One row surfaced to the table. Pure primitives so Textual widgets can bind."""

    key: str
    current_cost: float
    previous_cost: float
    delta_pct: float | None
    delta_abs: float


@dataclass
class LineItem:
    line_item: str
    cost: float


@dataclass
class CostDataset:
    group_by: GroupBy
    time_range_days: TimeRange
    rows: list[CostRow] = field(default_factory=list)
    details: dict[str, list[LineItem]] = field(default_factory=dict)
    source: Literal["live", "fixture"] = "fixture"
    # When present, the UI shows this as a warning banner but still renders rows.
    fallback_reason: str | None = None


# ── fixture path ──────────────────────────────────────────────────────────────


def load_fixture(
    group_by: GroupBy = "product",
    time_range_days: TimeRange = 30,
    *,
    fallback_reason: str | None = None,
) -> CostDataset:
    """Load `bakeoff_cost_rows.json` and reshape into a CostDataset.

    The fixture only has one group-by / time-range combination — we reuse it
    regardless of the requested params so the UI still renders something sane
    when live queries are unavailable. `fallback_reason` is surfaced as a banner.
    """
    if not FIXTURE_PATH.exists():
        # Worst case: hand back an empty dataset rather than raising.
        return CostDataset(
            group_by=group_by,
            time_range_days=time_range_days,
            source="fixture",
            fallback_reason=fallback_reason or f"Fixture not found at {FIXTURE_PATH}",
        )

    blob = json.loads(FIXTURE_PATH.read_text())
    rows: list[CostRow] = []
    for r in blob.get("rows", []):
        rows.append(
            CostRow(
                key=str(r["key"]),
                current_cost=float(r["current_cost"]),
                previous_cost=float(r["previous_cost"]),
                delta_pct=None if r.get("delta_pct") is None else float(r["delta_pct"]),
                delta_abs=float(r["delta_abs"]),
            )
        )
    details: dict[str, list[LineItem]] = {}
    for k, items in (blob.get("details") or {}).items():
        details[str(k)] = [
            LineItem(line_item=str(it["line_item"]), cost=float(it["cost"])) for it in items
        ]
    return CostDataset(
        group_by=group_by,
        time_range_days=time_range_days,
        rows=rows,
        details=details,
        source="fixture",
        fallback_reason=fallback_reason,
    )


# ── live path ─────────────────────────────────────────────────────────────────


def _group_by_flag(group_by: GroupBy) -> str:
    """Map the TUI's group-by literals to the flag strings understood by filters.py."""
    if group_by == "product":
        return "product"
    if group_by == "workspace":
        return "workspace"
    if group_by == "sku":
        return "sku"
    raise ValueError(f"Unknown group_by: {group_by!r}")


def _row_key(group_by: GroupBy, raw: dict[str, Any]) -> str:
    if group_by == "workspace":
        return str(raw.get("workspace_id") or "")
    if group_by == "product":
        return str(raw.get("product") or "")
    if group_by == "sku":
        return str(raw.get("sku_name") or "")
    return ""


def _to_float(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _pct_change(curr: float, prev: float | None) -> float | None:
    if prev is None or prev == 0:
        return None
    return (curr - prev) / prev * 100.0


def fetch_live(
    execu: SqlExecutor,
    *,
    group_by: GroupBy,
    time_range_days: TimeRange,
    today: date | None = None,
) -> CostDataset:
    """Run the cost_summary query and shape into a CostDataset.

    Mirrors `views/cost.build_cost_rows` but collapses to a single dimension
    (the current TUI scope only exposes product/workspace/sku).
    """
    _, price_table = resolve_pricing_source(execu, "auto")
    curr_start_d, curr_end_d, prev_start_d, prev_end_d = derive_windows(
        time_range_days, today=today
    )

    ws_frag, ws_binds = build_workspace_filter(None)
    tag_frag, tag_binds = build_tag_filter(None)
    group_subs = group_by_substitutions(_group_by_flag(group_by))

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
        "start_date": prev_start_d.isoformat(),
        "end_date": curr_end_d.isoformat(),
        "curr_start": curr_start_d.isoformat(),
        "curr_end": curr_end_d.isoformat(),
        "prev_start": prev_start_d.isoformat(),
        "prev_end": prev_end_d.isoformat(),
        **ws_binds,
        **tag_binds,
    }
    raw_rows = execu.query(sql, params=params)

    rows: list[CostRow] = []
    for r in raw_rows:
        key = _row_key(group_by, r)
        if not key:
            continue
        curr = _to_float(r.get("current_cost")) or 0.0
        prev = _to_float(r.get("previous_cost"))
        delta_abs = curr - (prev or 0.0)
        rows.append(
            CostRow(
                key=key,
                current_cost=curr,
                previous_cost=prev or 0.0,
                delta_pct=_pct_change(curr, prev),
                delta_abs=delta_abs,
            )
        )

    rows.sort(key=lambda r: r.current_cost, reverse=True)

    # Detail pane: top 5 line items per group key. We re-run the same cost_summary
    # template at a finer grain (sku_name), then bucket by the outer group key.
    details = _fetch_line_item_details(
        execu,
        price_table=price_table,
        group_by=group_by,
        curr_start=curr_start_d.isoformat(),
        curr_end=curr_end_d.isoformat(),
        prev_start=prev_start_d.isoformat(),
        prev_end=prev_end_d.isoformat(),
    )

    return CostDataset(
        group_by=group_by,
        time_range_days=time_range_days,
        rows=rows,
        details=details,
        source="live",
    )


def _fetch_line_item_details(
    execu: SqlExecutor,
    *,
    price_table: str,
    group_by: GroupBy,
    curr_start: str,
    curr_end: str,
    prev_start: str,
    prev_end: str,
) -> dict[str, list[LineItem]]:
    """Return top 5 line items (by current-period cost) per outer group key.

    For `product` / `workspace` grouping we break down by sku_name inside each
    bucket. For `sku` grouping the "line items" are the same skus — we instead
    break down by product so the detail pane is not a one-row no-op.
    """
    if group_by == "sku":
        inner_select, inner_group = "sku_name, product", "sku_name, product"
        outer_key, inner_key = "sku_name", "product"
    elif group_by == "workspace":
        inner_select, inner_group = "workspace_id, sku_name", "workspace_id, sku_name"
        outer_key, inner_key = "workspace_id", "sku_name"
    else:  # product
        inner_select, inner_group = "product, sku_name", "product, sku_name"
        outer_key, inner_key = "product", "sku_name"

    sql = render_query(
        "cost_summary",
        {
            "price_table": price_table,
            "workspace_filter": "",
            "tag_filter": "",
            "group_select": inner_select,
            "group_by": inner_group,
        },
    )
    try:
        raw = execu.query(
            sql,
            params={
                "start_date": prev_start,
                "end_date": curr_end,
                "curr_start": curr_start,
                "curr_end": curr_end,
                "prev_start": prev_start,
                "prev_end": prev_end,
            },
        )
    except Exception as e:
        # Detail breakdown is best-effort — main table already succeeded.
        print(f"tui: detail query failed: {e}", file=sys.stderr)
        return {}

    buckets: dict[str, list[LineItem]] = {}
    for r in raw:
        outer = str(r.get(outer_key) or "")
        inner = str(r.get(inner_key) or "")
        if not outer or not inner:
            continue
        cost = _to_float(r.get("current_cost")) or 0.0
        buckets.setdefault(outer, []).append(LineItem(line_item=inner, cost=cost))

    out: dict[str, list[LineItem]] = {}
    for k, items in buckets.items():
        items.sort(key=lambda li: li.cost, reverse=True)
        out[k] = items[:5]
    return out


def log_fallback(reason: str) -> None:
    """Print the mandated fallback breadcrumb to stderr (spec requirement #5)."""
    print(f"fallback to fixture: {reason}", file=sys.stderr)
