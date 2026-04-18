from unittest.mock import MagicMock

import pytest

from databricks_finops_dashboard.views.audit import CHECKS, run_checks


def test_cost_spikes_produces_findings() -> None:
    execu = MagicMock()
    execu.query.return_value = [
        {
            "workspace_id": "1",
            "product": "JOBS",
            "week": "2026-04-13",
            "weekly_cost": "1000.0",
            "prev_week": "700.0",
            "pct_change": "42.857",
        },
    ]
    findings = run_checks(
        execu,
        checks=["cost_spikes"],
        price_table="system.billing.list_prices",
        start_date="2026-02-17",
        end_date="2026-04-17",
        spike_threshold=25.0,
        idle_threshold=24.0,
    )
    assert len(findings) == 1
    f = findings[0]
    assert f["check"] == "cost_spikes"
    assert f["severity"] == "high"
    assert "42.9%" in f["detail"] or "42.86%" in f["detail"]


def test_unknown_check_raises() -> None:
    execu = MagicMock()
    with pytest.raises(KeyError):
        run_checks(
            execu,
            checks=["bogus"],
            price_table="system.billing.list_prices",
            start_date="x",
            end_date="y",
            spike_threshold=25.0,
            idle_threshold=24.0,
        )


def test_individual_check_failure_becomes_info_finding() -> None:
    execu = MagicMock()
    execu.query.side_effect = Exception("boom")
    findings = run_checks(
        execu,
        checks=["cost_spikes"],
        price_table="system.billing.list_prices",
        start_date="x",
        end_date="y",
        spike_threshold=25.0,
        idle_threshold=24.0,
    )
    assert len(findings) == 1
    assert findings[0]["severity"] == "info"
    assert "failed" in findings[0]["detail"].lower()


def test_registered_checks_cover_spec() -> None:
    assert set(CHECKS) == {
        "cost_spikes",
        "idle_warehouses",
        "zero_traffic_serving",
        "photon_eligible",
        "failed_jobs",
    }
