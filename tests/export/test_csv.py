from databricks_finops_dashboard.export.csv import cost_to_csv


def test_cost_csv_has_header_and_rows() -> None:
    rows = [
        {
            "dimensions": {"workspace_id": "1", "product": "JOBS"},
            "display_name": "prod",
            "current_cost": 100.0,
            "previous_cost": 80.0,
            "pct_change": 25.0,
        },
    ]
    blob = cost_to_csv(rows)
    text = blob.decode("utf-8")
    # Header is the union of dimension keys (deterministic order), then metrics.
    header = "workspace_id,product,display_name,current_cost,previous_cost,pct_change"
    assert text.startswith(header)
    assert "1,JOBS,prod" in text


def test_cost_csv_single_dim_grouping() -> None:
    rows = [
        {
            "dimensions": {"sku_name": "STANDARD"},
            "display_name": None,
            "current_cost": 1.0,
            "previous_cost": 1.0,
            "pct_change": 0.0,
        },
    ]
    text = cost_to_csv(rows).decode("utf-8")
    assert text.startswith("sku_name,display_name,current_cost,previous_cost,pct_change")
