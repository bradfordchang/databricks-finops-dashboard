from unittest.mock import MagicMock

from databricks_finops_dashboard.pricing import resolve_pricing_source


def test_uses_account_prices_when_available() -> None:
    execu = MagicMock()
    execu.query.return_value = [{"c": 1}]
    source, table = resolve_pricing_source(execu, override="auto")
    assert source == "account"
    assert table == "system.billing.account_prices"


def test_falls_back_to_list_prices_on_empty() -> None:
    execu = MagicMock()
    execu.query.return_value = [{"c": 0}]
    source, _ = resolve_pricing_source(execu, override="auto")
    assert source == "list"


def test_falls_back_on_error() -> None:
    execu = MagicMock()
    execu.query.side_effect = Exception("no perm")
    source, _ = resolve_pricing_source(execu, override="auto")
    assert source == "list"


def test_override_account_skips_probe() -> None:
    execu = MagicMock()
    source, table = resolve_pricing_source(execu, override="account")
    assert source == "account"
    execu.query.assert_not_called()


def test_override_list_skips_probe() -> None:
    execu = MagicMock()
    source, table = resolve_pricing_source(execu, override="list")
    assert source == "list"
    assert table == "system.billing.list_prices"
    execu.query.assert_not_called()
