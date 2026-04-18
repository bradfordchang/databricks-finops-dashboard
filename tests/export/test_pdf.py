from databricks_finops_dashboard.export.pdf import dashboard_to_pdf


def test_pdf_bytes_have_header_and_are_valid() -> None:
    blob = dashboard_to_pdf(
        title="Test Run",
        run_meta={"profile": "p", "pricing_source": "list", "window": "2026-03-19 → 2026-04-17"},
        cost_rows=[
            {
                "dimensions": {"workspace_id": "1", "product": "JOBS"},
                "display_name": "prod",
                "current_cost": 100.0,
                "previous_cost": 80.0,
                "pct_change": 25.0,
            }
        ],
        budget_rows=[],
        trend_points=[{"month": "Mar 2026", "cost": 100.0}],
        audit_findings=[],
    )
    assert blob.startswith(b"%PDF-")
    assert len(blob) > 1000
