from unittest.mock import MagicMock, patch

import pytest

from databricks_finops_dashboard.warehouse import (
    WarehouseError,
    list_warehouses,
    pick_warehouse_interactive,
    validate_warehouse,
)


def _mk(id_: str, name: str, state: str = "RUNNING", serverless: bool = True) -> MagicMock:
    wh = MagicMock()
    wh.id = id_
    wh.name = name
    wh.state.value = state
    wh.enable_serverless_compute = serverless
    return wh


def test_list_filters_and_sorts() -> None:
    client = MagicMock()
    client.warehouses.list.return_value = [
        _mk("2", "zeta"),
        _mk("1", "alpha"),
        _mk("3", "stopped", state="STOPPED"),
    ]
    out = list_warehouses(client, running_only=True)
    assert [w.id for w in out] == ["1", "2"]


def test_picker_prompts_and_returns_id() -> None:
    warehouses = [_mk("1", "alpha"), _mk("2", "beta")]
    with patch("builtins.input", return_value="2"):
        picked = pick_warehouse_interactive(warehouses)
    assert picked == "2"


def test_picker_rejects_invalid_choice() -> None:
    warehouses = [_mk("1", "a")]
    with patch("builtins.input", return_value="99"), pytest.raises(WarehouseError):
        pick_warehouse_interactive(warehouses)


def test_validate_accepts_running_warehouse() -> None:
    client = MagicMock()
    client.warehouses.get.return_value = _mk("1", "a", state="RUNNING")
    validate_warehouse(client, "1")  # no raise


def test_validate_rejects_missing() -> None:
    client = MagicMock()
    client.warehouses.get.side_effect = Exception("not found")
    with pytest.raises(WarehouseError):
        validate_warehouse(client, "bogus")
