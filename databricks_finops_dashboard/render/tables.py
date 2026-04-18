"""Rich Table builders. Pure — returns Table, doesn't print."""

from __future__ import annotations

from rich.table import Table

from ..types import AuditFinding, BudgetRow, CostRow
from .formatting import fmt_delta, fmt_money

_DIM_LABEL = {
    "workspace_id": "Workspace",
    "product": "Product",
    "sku_name": "SKU",
    "tag_value": "Tag value",
}


def cost_table(rows: list[CostRow]) -> Table:
    # Column set follows the first row's dimensions; rows should be homogeneous
    # since one SQL query produced them.
    dim_keys: list[str] = list(rows[0]["dimensions"].keys()) if rows else ["workspace_id"]
    t = Table(title="Cost", show_lines=True)
    for k in dim_keys:
        t.add_column(_DIM_LABEL.get(k, k))
    t.add_column("Previous", justify="right")
    t.add_column("Current", justify="right")
    t.add_column("Δ")
    for r in rows:
        cells = []
        for k in dim_keys:
            val = r["dimensions"].get(k, "")
            if k == "workspace_id" and r.get("display_name"):
                val = r["display_name"] or val
            cells.append(val)
        cells += [
            fmt_money(r["previous_cost"]),
            fmt_money(r["current_cost"]),
            fmt_delta(r.get("pct_change")),
        ]
        t.add_row(*cells)
    return t


def budget_table(rows: list[BudgetRow]) -> Table:
    # NOTE: BudgetRow is narrowed to {policy_id, period_cost} because
    # system.billing.budget_policy is not a documented system table; name/amount/pct
    # resolution is deferred to a future task that calls the Budget Policy REST API.
    t = Table(title="Budget status", show_lines=True)
    t.add_column("Policy")
    t.add_column("Period cost", justify="right")
    for r in rows:
        t.add_row(r["policy_id"], fmt_money(r["period_cost"]))
    return t


def audit_table(findings: list[AuditFinding]) -> Table:
    t = Table(title="Audit findings", show_lines=True)
    t.add_column("Check")
    t.add_column("Severity")
    t.add_column("Subject")
    t.add_column("Detail")
    if not findings:
        t.add_row("—", "—", "—", "No findings")
        return t
    for f in findings:
        t.add_row(f["check"], f["severity"], f["subject"], f["detail"])
    return t
