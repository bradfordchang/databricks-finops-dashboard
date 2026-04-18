from unittest.mock import MagicMock

from databricks_finops_dashboard.views.cost import build_budget_rows, build_cost_rows


def test_default_cost_rows_attach_workspace_names_and_pct_change() -> None:
    execu = MagicMock()
    # First call: cost_summary; second: workspaces_lookup
    execu.query.side_effect = [
        [
            {
                "workspace_id": "1",
                "product": "JOBS",
                "current_cost": "100.0",
                "previous_cost": "80.0",
            },
            {
                "workspace_id": "2",
                "product": "SQL",
                "current_cost": "50.0",
                "previous_cost": None,
            },
        ],
        [
            {"workspace_id": "1", "workspace_name": "prod"},
            {"workspace_id": "2", "workspace_name": "dev"},
        ],
    ]
    rows = build_cost_rows(
        execu,
        price_table="system.billing.list_prices",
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
    assert rows[0]["dimensions"] == {"workspace_id": "1", "product": "JOBS"}
    assert rows[0]["display_name"] == "prod"
    assert rows[0]["pct_change"] == 25.0
    assert rows[1]["pct_change"] is None  # prev_cost missing


def test_groupby_sku_returns_single_dim_rows() -> None:
    execu = MagicMock()
    execu.query.side_effect = [
        [{"sku_name": "STANDARD_DBU", "current_cost": "200.0", "previous_cost": "160.0"}],
        [],  # workspaces_lookup still queried but unused here
    ]
    rows = build_cost_rows(
        execu,
        price_table="system.billing.list_prices",
        curr_start="x",
        curr_end="y",
        prev_start="a",
        prev_end="b",
        start_date="a",
        end_date="y",
        group_by="sku",
        workspace_ids=None,
        tag_filters=None,
    )
    assert rows[0]["dimensions"] == {"sku_name": "STANDARD_DBU"}
    assert rows[0]["display_name"] is None
    assert rows[0]["pct_change"] == 25.0


def test_groupby_tag_returns_tag_value_rows() -> None:
    execu = MagicMock()
    execu.query.side_effect = [
        [{"tag_value": "data", "current_cost": "100.0", "previous_cost": "80.0"}],
        [],
    ]
    rows = build_cost_rows(
        execu,
        price_table="system.billing.list_prices",
        curr_start="x",
        curr_end="y",
        prev_start="a",
        prev_end="b",
        start_date="a",
        end_date="y",
        group_by="tag:team",
        workspace_ids=None,
        tag_filters=None,
    )
    assert rows[0]["dimensions"] == {"tag_value": "data"}


def test_workspace_ids_flow_as_named_binds() -> None:
    execu = MagicMock()
    execu.query.side_effect = [[], []]
    build_cost_rows(
        execu,
        price_table="system.billing.list_prices",
        curr_start="x",
        curr_end="y",
        prev_start="a",
        prev_end="b",
        start_date="a",
        end_date="y",
        group_by=None,
        workspace_ids=["123", "456"],
        tag_filters=None,
    )
    # First positional: sql; kwargs["params"] must include ws_0/ws_1 binds
    call = execu.query.call_args_list[0]
    assert call.kwargs["params"]["ws_0"] == "123"
    assert call.kwargs["params"]["ws_1"] == "456"
    assert "AND u.workspace_id IN (:ws_0, :ws_1)" in call.args[0]


def test_tag_filters_flow_as_named_binds() -> None:
    execu = MagicMock()
    execu.query.side_effect = [[], []]
    build_cost_rows(
        execu,
        price_table="system.billing.list_prices",
        curr_start="x",
        curr_end="y",
        prev_start="a",
        prev_end="b",
        start_date="a",
        end_date="y",
        group_by=None,
        workspace_ids=None,
        tag_filters={"team": "data"},
    )
    call = execu.query.call_args_list[0]
    assert call.kwargs["params"]["tag_team"] == "data"
    assert "custom_tags['team'] = :tag_team" in call.args[0]


def test_budget_rows_pass_through() -> None:
    execu = MagicMock()
    execu.query.return_value = [
        {"policy_id": "pol-abc", "period_cost": "1234.5"},
        {"policy_id": "pol-def", "period_cost": None},
    ]
    rows = build_budget_rows(
        execu,
        price_table="system.billing.list_prices",
        start_date="2026-04-01",
        end_date="2026-04-17",
        workspace_ids=None,
        tag_filters=None,
    )
    assert rows[0]["policy_id"] == "pol-abc"
    assert rows[0]["period_cost"] == 1234.5
    assert rows[1]["period_cost"] == 0.0  # None coerces to 0.0
