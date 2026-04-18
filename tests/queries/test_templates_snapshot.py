import pytest

from databricks_finops_dashboard.queries.loader import render_query

SPEC = [
    (
        "trend_monthly__default",
        "trend_monthly",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
    (
        "trend_monthly__with_filters",
        "trend_monthly",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "AND u.workspace_id IN (:ws_0)",
            "tag_filter": "AND custom_tags['team'] = :tag_team",
        },
    ),
    (
        "budget_status__default",
        "budget_status",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
    (
        "audit_cost_spikes__default",
        "audit_cost_spikes",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
    (
        "audit_cost_spikes__with_filters",
        "audit_cost_spikes",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "AND u.workspace_id IN (:ws_0)",
            "tag_filter": "AND custom_tags['team'] = :tag_team",
        },
    ),
    (
        "audit_idle_warehouses__default",
        "audit_idle_warehouses",
        {
            "workspace_filter": "",
        },
    ),
    (
        "audit_idle_warehouses__with_filters",
        "audit_idle_warehouses",
        {
            "workspace_filter": "AND w.workspace_id IN (:ws_0)",
        },
    ),
    (
        "audit_zero_traffic_serving__default",
        "audit_zero_traffic_serving",
        {
            "workspace_filter": "",
        },
    ),
    (
        "audit_zero_traffic_serving__with_filters",
        "audit_zero_traffic_serving",
        {
            "workspace_filter": "AND se.workspace_id IN (:ws_0)",
        },
    ),
    (
        "audit_photon_eligible__default",
        "audit_photon_eligible",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
    (
        "audit_photon_eligible__with_filters",
        "audit_photon_eligible",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "AND u.workspace_id IN (:ws_0)",
            "tag_filter": "AND custom_tags['team'] = :tag_team",
        },
    ),
    (
        "audit_failed_jobs__default",
        "audit_failed_jobs",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
    (
        "audit_failed_jobs__with_filters",
        "audit_failed_jobs",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "AND jrt.workspace_id IN (:ws_0)",
            "tag_filter": "AND custom_tags['team'] = :tag_team",
        },
    ),
    ("workspaces_lookup", "workspaces_lookup", {}),
]


@pytest.mark.parametrize("snap_name,template,subs", SPEC)
def test_template_snapshot(
    snap_name: str, template: str, subs: dict[str, str], snapshot: object
) -> None:
    sql = render_query(template, subs)
    snapshot.snapshot_dir = "tests/queries/snapshots"  # type: ignore[attr-defined]
    snapshot.assert_match(sql, f"{snap_name}.sql")  # type: ignore[attr-defined]
