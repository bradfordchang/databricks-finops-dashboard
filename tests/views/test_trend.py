from unittest.mock import MagicMock

from databricks_finops_dashboard.views.trend import build_trend_points


def test_formats_month_and_casts_cost() -> None:
    execu = MagicMock()
    execu.query.return_value = [
        {"month": "2025-11-01", "monthly_cost": "1200.50"},
        {"month": "2025-12-01", "monthly_cost": "1300.00"},
    ]
    pts = build_trend_points(
        execu,
        price_table="system.billing.list_prices",
        start_date="2025-10-01",
        end_date="2026-04-17",
        workspace_ids=None,
        tag_filters=None,
    )
    assert pts == [
        {"month": "Nov 2025", "cost": 1200.50},
        {"month": "Dec 2025", "cost": 1300.00},
    ]


def test_trend_applies_filters() -> None:
    execu = MagicMock()
    execu.query.return_value = []
    build_trend_points(
        execu,
        price_table="system.billing.list_prices",
        start_date="x",
        end_date="y",
        workspace_ids=["1"],
        tag_filters={"env": "prod"},
    )
    call = execu.query.call_args
    assert "AND u.workspace_id IN (:ws_0)" in call.args[0]
    assert "custom_tags['env'] = :tag_env" in call.args[0]
    assert call.kwargs["params"]["ws_0"] == "1"
    assert call.kwargs["params"]["tag_env"] == "prod"
