from __future__ import annotations

from databricks.sdk import WorkspaceClient

from databricks_finops_dashboard.pricing import resolve_pricing_source
from databricks_finops_dashboard.sql_exec import SqlExecutor
from databricks_finops_dashboard.views.audit import run_checks
from databricks_finops_dashboard.views.cost import build_budget_rows, build_cost_rows
from databricks_finops_dashboard.views.trend import build_trend_points


def test_live_cost(live_env: dict[str, str]) -> None:
    c = WorkspaceClient(host=live_env["DATABRICKS_HOST"], token=live_env["DATABRICKS_TOKEN"])
    ex = SqlExecutor(c, warehouse_id=live_env["TEST_WAREHOUSE_ID"])
    _, table = resolve_pricing_source(ex)
    rows = build_cost_rows(
        ex,
        price_table=table,
        curr_start="2026-03-19",
        curr_end="2026-04-17",
        prev_start="2026-02-17",
        prev_end="2026-03-18",
        start_date="2026-02-17",
        end_date="2026-04-17",
        group_by=None,
        workspace_ids=None,
        tag_filters=None,
    )
    assert isinstance(rows, list)
    budget_rows = build_budget_rows(
        ex,
        price_table=table,
        start_date="2026-02-17",
        end_date="2026-04-17",
        workspace_ids=None,
        tag_filters=None,
    )
    assert isinstance(budget_rows, list)


def test_live_trend(live_env: dict[str, str]) -> None:
    c = WorkspaceClient(host=live_env["DATABRICKS_HOST"], token=live_env["DATABRICKS_TOKEN"])
    ex = SqlExecutor(c, warehouse_id=live_env["TEST_WAREHOUSE_ID"])
    _, table = resolve_pricing_source(ex)
    points = build_trend_points(
        ex,
        price_table=table,
        start_date="2025-10-17",
        end_date="2026-04-17",
        workspace_ids=None,
        tag_filters=None,
    )
    assert isinstance(points, list)


def test_live_audit(live_env: dict[str, str]) -> None:
    c = WorkspaceClient(host=live_env["DATABRICKS_HOST"], token=live_env["DATABRICKS_TOKEN"])
    ex = SqlExecutor(c, warehouse_id=live_env["TEST_WAREHOUSE_ID"])
    _, table = resolve_pricing_source(ex)
    all_checks = [
        "cost_spikes",
        "idle_warehouses",
        "zero_traffic_serving",
        "photon_eligible",
        "failed_jobs",
    ]
    findings = run_checks(
        ex,
        checks=all_checks,
        price_table=table,
        start_date="2026-02-17",
        end_date="2026-04-17",
        spike_threshold=25.0,
        idle_threshold=24.0,
    )
    assert isinstance(findings, list)
