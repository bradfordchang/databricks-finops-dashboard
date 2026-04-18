"""Thin wrapper over the Databricks SQL Statement Execution API.

All SQL in this tool goes through SqlExecutor. One retry on transient errors.
Tests mock SqlExecutor (not the SDK) — see test_sql_exec for the interface.
"""

from __future__ import annotations

import time
from typing import Any

from databricks.sdk.service.sql import StatementParameterListItem


class SqlError(RuntimeError):
    pass


RETRYABLE = (TimeoutError, ConnectionError)


class SqlExecutor:
    def __init__(self, client: Any, warehouse_id: str, wait_timeout: str = "50s") -> None:
        self._client = client
        self._warehouse_id = warehouse_id
        self._wait_timeout = wait_timeout

    def query(self, statement: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Execute a parameterized SQL statement; return rows as list[dict]."""
        params = params or {}
        sdk_params = [
            StatementParameterListItem(name=k, value=_scalar_to_sdk(v)) for k, v in params.items()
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
                resp = self._await_terminal(resp)
                return _shape(resp)
            except RETRYABLE as e:
                last = e
                if attempts >= 2:
                    break
                time.sleep(1.0)
            except Exception as e:
                raise SqlError(str(e)) from e
        raise SqlError(f"Statement failed after retry: {last!r}")

    def _await_terminal(self, resp: Any, poll_interval: float = 2.0, timeout: float = 600.0) -> Any:
        """Poll get_statement until the statement reaches a terminal state."""
        start = time.monotonic()
        while _state_name(resp) in ("PENDING", "RUNNING"):
            if time.monotonic() - start > timeout:
                raise SqlError(f"Statement {resp.statement_id} did not complete within {timeout}s")
            time.sleep(poll_interval)
            resp = self._client.statement_execution.get_statement(resp.statement_id)
        return resp


def _scalar_to_sdk(v: Any) -> str:
    """SDK wants string values for parameters; Statement Execution API casts them."""
    if isinstance(v, (list, tuple)):
        raise SqlError(
            "Array parameters not supported by Statement Execution API. "
            "Flatten into the SQL or use an IN-list built from the named-bind list."
        )
    return str(v)


def _state_name(resp: Any) -> str:
    """Return state as a string whether the SDK hands back an enum or a raw string."""
    state = resp.status.state
    return state.value if hasattr(state, "value") else str(state)


def _shape(resp: Any) -> list[dict[str, Any]]:
    state = _state_name(resp)
    if state != "SUCCEEDED":
        error = getattr(resp.status, "error", None)
        detail = f": {error.message}" if error and getattr(error, "message", None) else ""
        raise SqlError(f"Statement state {state}{detail}")
    cols = [c.name for c in resp.manifest.schema.columns]
    data = resp.result.data_array or []
    return [dict(zip(cols, row, strict=False)) for row in data]
