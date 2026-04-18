"""Decide which price table this run will use.

All-or-nothing: `account_prices` if queryable and non-empty, else `list_prices`.
No per-SKU coalesce.
"""

from __future__ import annotations

from typing import Literal

from .sql_exec import SqlExecutor

PricingSource = Literal["account", "list"]

ACCOUNT_TABLE = "system.billing.account_prices"
LIST_TABLE = "system.billing.list_prices"


def resolve_pricing_source(execu: SqlExecutor, override: str = "auto") -> tuple[PricingSource, str]:
    if override == "account":
        return "account", ACCOUNT_TABLE
    if override == "list":
        return "list", LIST_TABLE
    # auto: probe
    try:
        rows = execu.query(
            f"SELECT COUNT(*) AS c FROM {ACCOUNT_TABLE}",
            params={},
        )
        c = int(rows[0]["c"]) if rows else 0
        if c > 0:
            return "account", ACCOUNT_TABLE
    except Exception:
        pass
    return "list", LIST_TABLE
