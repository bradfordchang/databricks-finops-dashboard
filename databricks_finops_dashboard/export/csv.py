"""CSV writers. One function per row shape; returns bytes."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping
from typing import Any


def _write(rows: Iterable[Mapping[str, object]], fields: list[str]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue().encode("utf-8")


def cost_to_csv(rows: list[dict[str, Any]]) -> bytes:
    if not rows:
        return _write(
            [],
            ["workspace_id", "display_name", "current_cost", "previous_cost", "pct_change"],
        )
    dim_keys = list(rows[0]["dimensions"].keys())
    fields = [*dim_keys, "display_name", "current_cost", "previous_cost", "pct_change"]
    flat = [
        {
            **r["dimensions"],
            "display_name": r.get("display_name"),
            "current_cost": r["current_cost"],
            "previous_cost": r["previous_cost"],
            "pct_change": r["pct_change"],
        }
        for r in rows
    ]
    return _write(flat, fields)


# DRIFT: BudgetRow is narrowed to {policy_id, period_cost} because
# system.billing.budget_policy is not a documented system table; policy name /
# budget-amount / pct-used resolution is deferred pending Budget Policy REST API.
def budget_to_csv(rows: list[dict[str, Any]]) -> bytes:
    return _write(rows, ["policy_id", "period_cost"])


def trend_to_csv(points: list[dict[str, Any]]) -> bytes:
    return _write(points, ["month", "cost"])


def audit_to_csv(findings: list[dict[str, Any]]) -> bytes:
    rows = [
        {**f, "metrics": ",".join(f"{k}={v}" for k, v in f.get("metrics", {}).items())}
        for f in findings
    ]
    return _write(rows, ["check", "severity", "subject", "detail", "metrics"])
