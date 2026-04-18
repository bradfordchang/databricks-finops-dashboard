import argparse
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from databricks_finops_dashboard.runner import run

_RPS_RV = ("list", "system.billing.list_prices")


def _args(**kw: Any) -> argparse.Namespace:
    ns = argparse.Namespace(
        subcommand="cost",
        profile=None,
        warehouse_id="wh1",
        pricing="auto",
        config_file=None,
        workspaces=None,
        time_range=30,
        tag=None,
        report_name=None,
        report_type=[],
        dir=None,
        volume=None,
        slack=None,
        group_by="workspace",
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


@patch("databricks_finops_dashboard.runner.build_client")
@patch("databricks_finops_dashboard.runner.validate_warehouse")
@patch("databricks_finops_dashboard.runner.resolve_pricing_source", return_value=_RPS_RV)
@patch("databricks_finops_dashboard.runner.build_cost_rows", return_value=[])
@patch("databricks_finops_dashboard.runner.build_budget_rows", return_value=[])
def test_cost_run_prints_and_exits_zero(
    bbr: Any, bcr: Any, rps: Any, vw: Any, bc: Any, capsys: Any
) -> None:
    bc.return_value = MagicMock()
    rc = run(_args())
    assert rc == 0
    out = capsys.readouterr().out
    assert "Cost by workspace" in out or "Cost" in out


@patch("databricks_finops_dashboard.runner.build_client")
@patch("databricks_finops_dashboard.runner.validate_warehouse")
@patch("databricks_finops_dashboard.runner.resolve_pricing_source", return_value=_RPS_RV)
@patch("databricks_finops_dashboard.runner.build_cost_rows", return_value=[])
@patch("databricks_finops_dashboard.runner.build_budget_rows", return_value=[])
def test_csv_export_uses_local_transport_when_dir_set(
    bbr: Any, bcr: Any, rps: Any, vw: Any, bc: Any, tmp_path: Any
) -> None:
    bc.return_value = MagicMock()
    args = _args(report_name="r", report_type=["csv"], dir=str(tmp_path))
    rc = run(args)
    assert rc == 0
    assert (tmp_path / "r_cost.csv").exists()


def test_slack_requires_bot_token_env(monkeypatch: Any) -> None:
    """--slack without SLACK_BOT_TOKEN must fail BEFORE any client build / query."""
    monkeypatch.delenv("SLACK_BOT_TOKEN", raising=False)
    with patch("databricks_finops_dashboard.runner.build_client") as bc:
        with pytest.raises(SystemExit, match="SLACK_BOT_TOKEN"):
            run(_args(slack="#finops", report_name="r", report_type=["csv"]))
        bc.assert_not_called()


@patch("databricks_finops_dashboard.runner.build_client")
@patch("databricks_finops_dashboard.runner.validate_warehouse")
@patch("databricks_finops_dashboard.runner.resolve_pricing_source", return_value=_RPS_RV)
@patch("databricks_finops_dashboard.runner.build_cost_rows", return_value=[])
@patch("databricks_finops_dashboard.runner.build_budget_rows", return_value=[])
def test_cost_run_passes_group_by_and_tag_filters(
    bbr: Any, bcr: Any, rps: Any, vw: Any, bc: Any
) -> None:
    """Runner must thread --group-by and --tag filters through to the view."""
    bc.return_value = MagicMock()
    rc = run(_args(group_by="tag:team", tag={"env": "prod"}))
    assert rc == 0
    kwargs = bcr.call_args.kwargs
    assert kwargs["group_by"] == "tag:team"
    assert kwargs["tag_filters"] == {"env": "prod"}
