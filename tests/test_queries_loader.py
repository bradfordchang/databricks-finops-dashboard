import pytest

from databricks_finops_dashboard.queries.loader import QueryError, render_query


def test_renders_with_price_table() -> None:
    sql = render_query("_example", {"price_table": "system.billing.list_prices"})
    assert "system.billing.list_prices" in sql
    assert "{price_table}" not in sql


def test_rejects_unknown_price_table() -> None:
    with pytest.raises(QueryError):
        render_query("_example", {"price_table": "evil; DROP TABLE foo"})


def test_rejects_missing_template() -> None:
    with pytest.raises(QueryError):
        render_query("nope", {})


def test_substitutes_group_select_and_group_by() -> None:
    sql = render_query(
        "_example",
        {
            "price_table": "system.billing.list_prices",
            "group_select": "workspace_id, product",
            "group_by": "workspace_id, product",
        },
    )
    assert "{group_select}" not in sql
    assert "{group_by}" not in sql
    assert "workspace_id, product" in sql


def test_rejects_group_select_not_in_allowlist() -> None:
    with pytest.raises(QueryError):
        render_query(
            "_example",
            {
                "price_table": "system.billing.list_prices",
                "group_select": "foo; DROP TABLE bar",
                "group_by": "foo",
            },
        )


def test_substitutes_tag_key_into_group() -> None:
    sql = render_query(
        "_example",
        {
            "price_table": "system.billing.list_prices",
            "group_select": "custom_tags['team'] AS tag_value",
            "group_by": "custom_tags['team']",
        },
    )
    assert "custom_tags['team']" in sql


def test_substitutes_workspace_and_tag_filters() -> None:
    sql = render_query(
        "_example",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "AND u.workspace_id IN (:ws_0, :ws_1)",
            "tag_filter": "AND custom_tags['team'] = :tag_team",
        },
    )
    assert "{workspace_filter}" not in sql
    assert "{tag_filter}" not in sql
    assert "AND u.workspace_id IN (:ws_0, :ws_1)" in sql


def test_empty_filter_fragments_leave_blanks() -> None:
    sql = render_query(
        "_example",
        {
            "price_table": "system.billing.list_prices",
            "workspace_filter": "",
            "tag_filter": "",
        },
    )
    assert "{workspace_filter}" not in sql
    assert "{tag_filter}" not in sql
