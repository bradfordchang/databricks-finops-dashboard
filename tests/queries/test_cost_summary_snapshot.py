import pytest

from databricks_finops_dashboard.queries.loader import render_query

CASES = [
    (
        "cost_summary__default",
        {
            "price_table": "system.billing.list_prices",
            "group_select": "workspace_id, product",
            "group_by": "workspace_id, product",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
    (
        "cost_summary__groupby_workspace",
        {
            "price_table": "system.billing.list_prices",
            "group_select": "workspace_id",
            "group_by": "workspace_id",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
    (
        "cost_summary__groupby_sku",
        {
            "price_table": "system.billing.list_prices",
            "group_select": "sku_name",
            "group_by": "sku_name",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
    (
        "cost_summary__groupby_tag_team",
        {
            "price_table": "system.billing.list_prices",
            "group_select": "custom_tags['team'] AS tag_value",
            "group_by": "custom_tags['team']",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
    (
        "cost_summary__with_workspace_filter",
        {
            "price_table": "system.billing.list_prices",
            "group_select": "workspace_id, product",
            "group_by": "workspace_id, product",
            "workspace_filter": "AND u.workspace_id IN (:ws_0, :ws_1)",
            "tag_filter": "",
        },
    ),
    (
        "cost_summary__with_tag_filter",
        {
            "price_table": "system.billing.list_prices",
            "group_select": "workspace_id, product",
            "group_by": "workspace_id, product",
            "workspace_filter": "",
            "tag_filter": "AND custom_tags['team'] = :tag_team",
        },
    ),
    (
        "cost_summary__account_prices",
        {
            "price_table": "system.billing.account_prices",
            "group_select": "workspace_id, product",
            "group_by": "workspace_id, product",
            "workspace_filter": "",
            "tag_filter": "",
        },
    ),
]


@pytest.mark.parametrize("snap_name,subs", CASES)
def test_cost_summary_snapshot(snap_name: str, subs: dict[str, str], snapshot: object) -> None:
    sql = render_query("cost_summary", subs)
    snapshot.snapshot_dir = "tests/queries/snapshots"  # type: ignore[attr-defined]
    snapshot.assert_match(sql, f"{snap_name}.sql")  # type: ignore[attr-defined]
