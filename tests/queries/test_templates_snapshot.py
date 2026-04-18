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
    ("workspaces_lookup", "workspaces_lookup", {}),
]


@pytest.mark.parametrize("snap_name,template,subs", SPEC)
def test_template_snapshot(
    snap_name: str, template: str, subs: dict[str, str], snapshot: object
) -> None:
    sql = render_query(template, subs)
    snapshot.snapshot_dir = "tests/queries/snapshots"  # type: ignore[attr-defined]
    snapshot.assert_match(sql, f"{snap_name}.sql")  # type: ignore[attr-defined]
