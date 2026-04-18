"""Typed dict shapes for view-layer outputs. No logic — only structure."""

from typing import Literal, TypedDict

Severity = Literal["high", "medium", "info"]
PricingSource = Literal["account", "list"]


class CostRow(TypedDict):
    """One row of the cost view.

    `dimensions` holds whatever the SQL grouped by — for the default
    cost view that's {"workspace_id": ..., "product": ...}; for
    `--group-by sku` it's just {"sku_name": ...}; for `--group-by tag:team`
    it's {"tag_value": ...}. Keeps rendering/export generic.
    """

    dimensions: dict[str, str]
    display_name: str | None
    current_cost: float
    previous_cost: float
    pct_change: float | None


class BudgetRow(TypedDict):
    """Budget-policy spend aggregate.

    Sourced from `budget_status.sql`, which returns only `policy_id` and
    `period_cost` because `system.billing.budget_policy` is not a documented
    system table. Policy name / budget-amount / pct-used resolution is deferred
    to a future task that calls the Budget Policy REST API.
    """

    policy_id: str
    period_cost: float


class TrendPoint(TypedDict):
    month: str  # "Mar 2026"
    cost: float


class AuditFinding(TypedDict):
    check: str
    severity: Severity
    subject: str
    detail: str
    metrics: dict[str, float]


class RunContext(TypedDict):
    """Everything a view needs to know about the current run."""

    profile: str
    account_id: str | None
    warehouse_id: str
    pricing_source: PricingSource
    window_start: str  # ISO date
    window_end: str
    workspace_ids: list[str] | None  # None = no filter
    tag_filters: dict[str, str]
    group_by: str | None  # None = default; else "workspace"|"product"|"sku"|"tag:<key>"
