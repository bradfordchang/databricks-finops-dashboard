from io import StringIO

from rich.console import Console
from rich.table import Table

from databricks_finops_dashboard.render.tables import audit_table, budget_table, cost_table
from databricks_finops_dashboard.types import BudgetRow, CostRow


def _render(table: Table) -> str:
    buf = StringIO()
    Console(file=buf, force_terminal=False, width=200).print(table)
    return buf.getvalue()


def test_cost_table_includes_rows() -> None:
    rows: list[CostRow] = [
        {
            "dimensions": {"workspace_id": "1", "product": "JOBS"},
            "display_name": "prod",
            "current_cost": 100.0,
            "previous_cost": 80.0,
            "pct_change": 25.0,
        }
    ]
    out = _render(cost_table(rows))
    assert "prod" in out
    assert "JOBS" in out
    assert "$100.00" in out
    assert "25.00%" in out


def test_cost_table_single_dim_grouping() -> None:
    rows: list[CostRow] = [
        {
            "dimensions": {"sku_name": "STANDARD_DBU"},
            "display_name": None,
            "current_cost": 10.0,
            "previous_cost": 5.0,
            "pct_change": 100.0,
        }
    ]
    out = _render(cost_table(rows))
    assert "STANDARD_DBU" in out
    assert "100.00%" in out


def test_budget_table_shows_policy_cost() -> None:
    rows: list[BudgetRow] = [{"policy_id": "p1", "period_cost": 1100.0}]
    out = _render(budget_table(rows))
    assert "p1" in out
    assert "$1,100.00" in out


def test_audit_table_empty_state() -> None:
    out = _render(audit_table([]))
    assert "No findings" in out
