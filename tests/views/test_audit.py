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


def test_idle_warehouses_produces_finding() -> None:
    execu = MagicMock()
    execu.query.return_value = [
        {
            "workspace_id": "ws1",
            "warehouse_id": "wh1",
            "warehouse_name": "MyWarehouse",
            "warehouse_type": "CLASSIC",
            "warehouse_size": "SMALL",
            "query_count": "2",
            "query_span_hours": "36",
        },
    ]
    findings = run_checks(
        execu,
        checks=["idle_warehouses"],
        price_table="system.billing.list_prices",
        start_date="2026-02-17",
        end_date="2026-04-17",
        spike_threshold=25.0,
        idle_threshold=24.0,
    )
    assert len(findings) == 1
    f = findings[0]
    assert f["check"] == "idle_warehouses"
    assert f["severity"] == "medium"
    assert "36" in f["detail"]
    assert "2" in f["detail"]


def test_zero_traffic_serving_produces_finding() -> None:
    execu = MagicMock()
    execu.query.return_value = [
        {
            "workspace_id": "ws1",
            "endpoint_id": "ep1",
            "endpoint_name": "my-endpoint",
            "served_entity_id": "se1",
            "served_entity_name": "my-model",
            "entity_type": "FEATURE_SPEC",
            "request_count": "0",
            "last_request_time": "2026-03-01T10:00:00",
        },
    ]
    findings = run_checks(
        execu,
        checks=["zero_traffic_serving"],
        price_table="system.billing.list_prices",
        start_date="2026-02-17",
        end_date="2026-04-17",
        spike_threshold=25.0,
        idle_threshold=24.0,
    )
    assert len(findings) == 1
    f = findings[0]
    assert f["check"] == "zero_traffic_serving"
    assert f["severity"] == "info"
    assert "0 requests" in f["detail"]


def test_photon_eligible_produces_finding() -> None:
    execu = MagicMock()
    execu.query.return_value = [
        {
            "workspace_id": "ws1",
            "product": "JOBS",
            "sku_name": "ENTERPRISE_JOBS_COMPUTE",
            "dbus": "500.0",
            "cost": "250.0",
        },
    ]
    findings = run_checks(
        execu,
        checks=["photon_eligible"],
        price_table="system.billing.list_prices",
        start_date="2026-02-17",
        end_date="2026-04-17",
        spike_threshold=25.0,
        idle_threshold=24.0,
    )
    assert len(findings) == 1
    f = findings[0]
    assert f["check"] == "photon_eligible"
    assert f["severity"] == "medium"
    assert "500" in f["detail"]
    assert f["metrics"]["dbus"] == 500.0
    assert f["metrics"]["cost"] == 250.0


def test_failed_jobs_produces_finding() -> None:
    execu = MagicMock()
    execu.query.return_value = [
        {
            "workspace_id": "ws1",
            "job_id": "42",
            "job_name": "nightly-etl",
            "run_id": "999",
            "termination_code": "CLUSTER_REQUEST_LIMIT_REACHED",
            "run_start": "2026-04-10T02:00:00",
            "run_end": "2026-04-10T02:45:00",
            "run_cost": "12.50",
        },
    ]
    findings = run_checks(
        execu,
        checks=["failed_jobs"],
        price_table="system.billing.list_prices",
        start_date="2026-02-17",
        end_date="2026-04-17",
        spike_threshold=25.0,
        idle_threshold=24.0,
    )
    assert len(findings) == 1
    f = findings[0]
    assert f["check"] == "failed_jobs"
    assert f["severity"] == "medium"
    assert "CLUSTER_REQUEST_LIMIT_REACHED" in f["detail"]
    assert f["metrics"]["run_cost"] == 12.50
