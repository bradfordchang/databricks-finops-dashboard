from databricks_finops_dashboard.types import AuditFinding, BudgetRow, CostRow, TrendPoint


def test_cost_row_shape() -> None:
    row: CostRow = {
        "dimensions": {"workspace_id": "123", "product": "JOBS"},
        "display_name": "prod",
        "current_cost": 100.0,
        "previous_cost": 80.0,
        "pct_change": 25.0,
    }
    assert row["dimensions"]["product"] == "JOBS"
    assert row["display_name"] == "prod"


def test_cost_row_single_dim_grouping() -> None:
    # When --group-by sku is used, dimensions has a single key.
    row: CostRow = {
        "dimensions": {"sku_name": "STANDARD_DBU"},
        "display_name": None,
        "current_cost": 50.0,
        "previous_cost": 40.0,
        "pct_change": 25.0,
    }
    assert "workspace_id" not in row["dimensions"]


def test_trend_point_shape() -> None:
    point: TrendPoint = {"month": "Mar 2026", "cost": 1234.56}
    assert point["month"] == "Mar 2026"


def test_audit_finding_shape() -> None:
    finding: AuditFinding = {
        "check": "cost_spikes",
        "severity": "high",
        "subject": "prod / JOBS",
        "detail": "+42.1% week over week",
        "metrics": {"pct_change": 42.1, "current": 1000.0, "previous": 704.0},
    }
    assert finding["severity"] == "high"


def test_budget_row_shape() -> None:
    row: BudgetRow = {
        "policy_name": "team-a",
        "workspace_id": "123",
        "budget_amount": 1000.0,
        "actual_spend": 800.0,
        "pct_used": 80.0,
    }
    assert row["pct_used"] == 80.0
