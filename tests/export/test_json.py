import json

from databricks_finops_dashboard.export.json import dashboard_to_json


def test_dashboard_json_contains_sections() -> None:
    blob = dashboard_to_json(
        run_meta={
            "profile": "p",
            "pricing_source": "list",
            "account_id": "a",
            "window": {"curr_start": "x", "curr_end": "y"},
        },
        cost_rows=[],
        budget_rows=[],
        trend_points=[],
        audit_findings=[],
    )
    data = json.loads(blob)
    assert data["run"]["profile"] == "p"
    assert "cost" in data and "budget" in data and "trend" in data and "audit" in data
