"""Thin wrapper over the Databricks SQL Statement Execution API.

All SQL in this tool goes through SqlExecutor. One retry on transient errors.
Tests mock SqlExecutor (not the SDK) — see test_sql_exec for the interface.
"""
from __future__ import annotations

import time
from typing import Any


class SqlError(RuntimeError):
    pass


RETRYABLE = (TimeoutError, ConnectionError)


class SqlExecutor:
    def __init__(self, client: Any, warehouse_id: str, wait_timeout: str = "50s") -> None:
        self._client = client
        self._warehouse_id = warehouse_id
        self._wait_timeout = wait_timeout

    def query(
        self, statement: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Execute a parameterized SQL statement; return rows as list[dict]."""
        params = params or {}
        sdk_params = [
            {"name": k, "value": _scalar_to_sdk(v)} for k, v in params.items()
        ]
        attempts = 0
        last: Exception | None = None
        while attempts < 2:
            attempts += 1
            try:
                resp = self._client.statement_execution.execute_statement(
                    statement=statement,
                    warehouse_id=self._warehouse_id,
                    parameters=sdk_params,
                    wait_timeout=self._wait_timeout,
                )
                return _shape(resp)
            except RETRYABLE as e:
                last = e
                if attempts >= 2:
                    break
                time.sleep(1.0)
            except Exception as e:
                raise SqlError(str(e)) from e
        raise SqlError(f"Statement failed after retry: {last!r}")


def _scalar_to_sdk(v: Any) -> str:
    """SDK wants string values for parameters; Statement Execution API casts them."""
    if isinstance(v, (list, tuple)):
        raise SqlError(
            "Array parameters not supported by Statement Execution API. "
            "Flatten into the SQL or use an IN-list built from the named-bind list."
        )
    return str(v)


def _shape(resp: Any) -> list[dict[str, Any]]:
    if resp.status.state != "SUCCEEDED":
        raise SqlError(f"Statement state {resp.status.state}")
    cols = [c.name for c in resp.manifest.schema.columns]
    data = resp.result.data_array or []
    return [dict(zip(cols, row, strict=False)) for row in data]
