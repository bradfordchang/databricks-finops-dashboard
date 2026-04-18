from typing import Any
from unittest.mock import MagicMock

import pytest

from databricks_finops_dashboard.sql_exec import SqlError, SqlExecutor


def _mock_col(name: str) -> Any:
    col = MagicMock()
    col.name = name
    return col


def test_returns_rows_as_list_of_dicts() -> None:
    client = MagicMock()
    resp = MagicMock()
    resp.status.state = "SUCCEEDED"
    resp.manifest.schema.columns = [_mock_col("x"), _mock_col("y")]
    resp.result.data_array = [["1", "a"], ["2", "b"]]
    client.statement_execution.execute_statement.return_value = resp

    execu = SqlExecutor(client, warehouse_id="wh1")
    rows = execu.query("SELECT 1", params={})
    assert rows == [{"x": "1", "y": "a"}, {"x": "2", "y": "b"}]


def test_retries_once_on_retryable_error() -> None:
    client = MagicMock()
    ok = MagicMock()
    ok.status.state = "SUCCEEDED"
    ok.manifest.schema.columns = []
    ok.result.data_array = []
    client.statement_execution.execute_statement.side_effect = [
        TimeoutError("boom"),
        ok,
    ]
    execu = SqlExecutor(client, warehouse_id="wh1")
    rows = execu.query("SELECT 1", params={})
    assert rows == []
    assert client.statement_execution.execute_statement.call_count == 2


def test_raises_after_second_failure() -> None:
    client = MagicMock()
    client.statement_execution.execute_statement.side_effect = TimeoutError("boom")
    execu = SqlExecutor(client, warehouse_id="wh1")
    with pytest.raises(SqlError):
        execu.query("SELECT 1", params={})
