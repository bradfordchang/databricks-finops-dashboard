# Databricks FinOps Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a clean-room Python CLI (`databricks-finops`) that reports Databricks cost, trend, and audit findings using system tables, with CSV/JSON/PDF export and Slack/UC-Volume transport.

**Architecture:** Three layers — CLI/config, views (cost/trend/audit) that run SQL templates, and render/export/transport. SQL is the source of truth; Python shapes and displays results. No pandas/polars; stdlib-only for data handling.

**Tech Stack:** Python 3.10+, `databricks-sdk`, `rich`, `reportlab`, `pyyaml`, `tomli`, `slack-sdk`, `pytest` + `pytest-snapshot`. Managed with `uv`.

**Spec:** [docs/superpowers/specs/2026-04-17-databricks-finops-dashboard-design.md](../specs/2026-04-17-databricks-finops-dashboard-design.md)

**Source-of-truth note:** The Databricks system-table schemas (column names, nested struct paths like `pricing.default`, presence of `workspaces_latest`, etc.) will be verified against the live docs during implementation. Tasks that write SQL include an explicit schema-verification step before the query is finalized.

**Working directory:** `/Users/bradford.chang/Devel/databricks-finops-dashboard`

---

## Phase 0 — Repo scaffolding

### Task 1: Initialize Python project with uv

**Files:**
- Create: `pyproject.toml`
- Create: `databricks_finops_dashboard/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/test_smoke.py`

- [ ] **Step 1: Initialize the project with uv**

Run:
```bash
cd /Users/bradford.chang/Devel/databricks-finops-dashboard
uv init --lib --name databricks-finops-dashboard --package .
```

Expected: creates `pyproject.toml`, `src/` layout, `README.md`. If `uv init` rejects the non-empty dir, fall back to `uv init --lib --name databricks-finops-dashboard --package . --no-readme` or create `pyproject.toml` manually per the template below.

- [ ] **Step 2: Pin Python version and runtime deps**

Edit `pyproject.toml` so the `[project]` section reads:

```toml
[project]
name = "databricks-finops-dashboard"
version = "0.1.0"
description = "Databricks cost, trend, and audit reporting from system tables."
requires-python = ">=3.10"
dependencies = [
    "databricks-sdk>=0.30.0",
    "rich>=13.0",
    "reportlab>=4.0",
    "pyyaml>=6.0",
    "tomli>=2.0 ; python_version < '3.11'",
    "slack-sdk>=3.20",
]

[project.scripts]
databricks-finops = "databricks_finops_dashboard.cli:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["databricks_finops_dashboard"]
```

- [ ] **Step 3: Add dev deps**

Run:
```bash
uv add --dev pytest pytest-snapshot ruff mypy
```

Expected: dev section populated in `pyproject.toml`, `.venv/` created.

- [ ] **Step 4: Move/create package under flat layout**

If `uv init --package` created `src/databricks_finops_dashboard/`, move it to the top level (spec uses flat layout):

```bash
mv src/databricks_finops_dashboard databricks_finops_dashboard
rmdir src 2>/dev/null || true
```

Update `[tool.hatch.build.targets.wheel]` if needed so `packages = ["databricks_finops_dashboard"]`.

- [ ] **Step 5: Write the smoke test**

Create `tests/__init__.py` (empty) and `tests/test_smoke.py`:

```python
def test_package_imports():
    import databricks_finops_dashboard  # noqa: F401
```

- [ ] **Step 6: Run the test**

Run: `uv run pytest tests/test_smoke.py -v`
Expected: PASS.

- [ ] **Step 7: Configure ruff + mypy**

Append to `pyproject.toml`:

```toml
[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "SIM"]

[tool.mypy]
python_version = "3.10"
strict = true
files = ["databricks_finops_dashboard", "tests"]
```

- [ ] **Step 8: Verify tooling**

Run in parallel:
```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

Fix any issues (empty files may need `# noqa` or mypy ignore).

- [ ] **Step 9: Commit**

```bash
git add pyproject.toml uv.lock databricks_finops_dashboard/ tests/
git commit -m "$(cat <<'EOF'
Scaffold uv project with runtime + dev deps

Flat-layout package, pytest + ruff + mypy configured, smoke test green.

Co-authored-by: Isaac
EOF
)"
```

Note: `uv.lock` is currently gitignored. Un-gitignore it for this repo (lockfiles belong in source control). Edit `.gitignore` to remove `uv.lock` before staging.

---

### Task 2: Define shared types

**Files:**
- Create: `databricks_finops_dashboard/types.py`
- Create: `tests/test_types.py`

- [ ] **Step 1: Write the test**

```python
from databricks_finops_dashboard.types import CostRow, TrendPoint, AuditFinding, BudgetRow

def test_cost_row_shape():
    row: CostRow = {
        "dimensions": {"workspace_id": "123", "product": "JOBS"},
        "display_name": "prod",
        "current_cost": 100.0,
        "previous_cost": 80.0,
        "pct_change": 25.0,
    }
    assert row["dimensions"]["product"] == "JOBS"
    assert row["display_name"] == "prod"

def test_cost_row_single_dim_grouping():
    # When --group-by sku is used, dimensions has a single key.
    row: CostRow = {
        "dimensions": {"sku_name": "STANDARD_DBU"},
        "display_name": None,
        "current_cost": 50.0,
        "previous_cost": 40.0,
        "pct_change": 25.0,
    }
    assert "workspace_id" not in row["dimensions"]

def test_trend_point_shape():
    point: TrendPoint = {"month": "Mar 2026", "cost": 1234.56}
    assert point["month"] == "Mar 2026"

def test_audit_finding_shape():
    finding: AuditFinding = {
        "check": "cost_spikes",
        "severity": "high",
        "subject": "prod / JOBS",
        "detail": "+42.1% week over week",
        "metrics": {"pct_change": 42.1, "current": 1000.0, "previous": 704.0},
    }
    assert finding["severity"] == "high"

def test_budget_row_shape():
    row: BudgetRow = {
        "policy_name": "team-a",
        "workspace_id": "123",
        "budget_amount": 1000.0,
        "actual_spend": 800.0,
        "pct_used": 80.0,
    }
    assert row["pct_used"] == 80.0
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_types.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement types**

```python
"""Typed dict shapes for view-layer outputs. No logic — only structure."""
from typing import Literal, TypedDict

Severity = Literal["high", "medium", "info"]
PricingSource = Literal["account", "list"]


class CostRow(TypedDict):
    """One row of the cost view.

    `dimensions` holds whatever the SQL grouped by — for the default
    cost view that's {"workspace_id": ..., "product": ...}; for
    `--group-by sku` it's just {"sku_name": ...}; for `--group-by tag:team`
    it's {"tag_value": ...}. Keeps rendering/export generic.
    """

    dimensions: dict[str, str]
    display_name: str | None
    current_cost: float
    previous_cost: float
    pct_change: float | None


class BudgetRow(TypedDict):
    policy_name: str
    workspace_id: str
    budget_amount: float
    actual_spend: float
    pct_used: float


class TrendPoint(TypedDict):
    month: str  # "Mar 2026"
    cost: float


class AuditFinding(TypedDict):
    check: str
    severity: Severity
    subject: str
    detail: str
    metrics: dict[str, float]


class RunContext(TypedDict):
    """Everything a view needs to know about the current run."""

    profile: str
    account_id: str | None
    warehouse_id: str
    pricing_source: PricingSource
    window_start: str  # ISO date
    window_end: str
    workspace_ids: list[str] | None  # None = no filter
    tag_filters: dict[str, str]
    group_by: str | None  # None = default (workspace_id, product); else "workspace" | "product" | "sku" | "tag:<key>"
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_types.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/types.py tests/test_types.py
git commit -m "$(cat <<'EOF'
Add typed dicts for view outputs

CostRow, BudgetRow, TrendPoint, AuditFinding, RunContext. No logic.

Co-authored-by: Isaac
EOF
)"
```

---

## Phase 1 — Configuration and auth

### Task 3: Config file loader

**Files:**
- Create: `databricks_finops_dashboard/config.py`
- Create: `tests/test_config.py`
- Create: `tests/fixtures/config.toml`
- Create: `tests/fixtures/config.yaml`
- Create: `tests/fixtures/config.json`

- [ ] **Step 1: Write the test**

```python
from pathlib import Path
from databricks_finops_dashboard.config import load_config_file, merge_config, Config

FIXTURES = Path(__file__).parent / "fixtures"

def test_loads_toml():
    cfg = load_config_file(FIXTURES / "config.toml")
    assert cfg["profile"] == "customer-prod"
    assert cfg["time_range"] == 30

def test_loads_yaml():
    cfg = load_config_file(FIXTURES / "config.yaml")
    assert cfg["profile"] == "customer-prod"

def test_loads_json():
    cfg = load_config_file(FIXTURES / "config.json")
    assert cfg["profile"] == "customer-prod"

def test_rejects_unknown_format(tmp_path):
    f = tmp_path / "config.ini"
    f.write_text("nope")
    try:
        load_config_file(f)
        assert False, "should have raised"
    except ValueError as e:
        assert "unsupported" in str(e).lower()

def test_merge_cli_overrides_file():
    file_cfg = {"profile": "a", "time_range": 30}
    cli = {"profile": "b", "time_range": None}
    merged = merge_config(file_cfg, cli)
    assert merged["profile"] == "b"
    assert merged["time_range"] == 30  # cli None doesn't override
```

Populate fixtures with matching content (profile="customer-prod", time_range=30).

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_config.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `config.py`**

```python
"""Load config from TOML/YAML/JSON and merge with CLI overrides."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TypedDict

import yaml

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore[import-not-found]


class Config(TypedDict, total=False):
    profile: str
    warehouse_id: str
    pricing: str
    workspaces: list[str]
    time_range: int | str
    tag: list[str]
    report_name: str
    report_type: list[str]
    dir: str
    volume: str
    slack: str
    group_by: str
    checks: list[str]
    spike_threshold: float
    idle_threshold: float


def load_config_file(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    suffix = p.suffix.lower()
    text = p.read_text()
    if suffix == ".toml":
        return tomllib.loads(text)
    if suffix in (".yaml", ".yml"):
        return yaml.safe_load(text) or {}
    if suffix == ".json":
        return json.loads(text)
    raise ValueError(f"Unsupported config format: {suffix}")


def merge_config(file_cfg: dict[str, Any], cli_cfg: dict[str, Any]) -> dict[str, Any]:
    """CLI overrides file, but only when CLI value is not None."""
    merged = dict(file_cfg)
    for k, v in cli_cfg.items():
        if v is not None:
            merged[k] = v
    return merged
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_config.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/config.py tests/test_config.py tests/fixtures/
git commit -m "$(cat <<'EOF'
Add config loader for TOML/YAML/JSON with CLI-override merge

Co-authored-by: Isaac
EOF
)"
```

---

### Task 4: SQL executor wrapper

**Files:**
- Create: `databricks_finops_dashboard/sql_exec.py`
- Create: `tests/test_sql_exec.py`

- [ ] **Step 1: Write the test**

```python
from unittest.mock import MagicMock
import pytest
from databricks_finops_dashboard.sql_exec import SqlExecutor, SqlError

def test_returns_rows_as_list_of_dicts():
    client = MagicMock()
    # Shape the SDK's response: columns + data_array
    resp = MagicMock()
    resp.status.state = "SUCCEEDED"
    resp.manifest.schema.columns = [
        MagicMock(name="x"), MagicMock(name="y"),
    ]
    resp.manifest.schema.columns[0].name = "x"
    resp.manifest.schema.columns[1].name = "y"
    resp.result.data_array = [["1", "a"], ["2", "b"]]
    client.statement_execution.execute_statement.return_value = resp

    execu = SqlExecutor(client, warehouse_id="wh1")
    rows = execu.query("SELECT 1", params={})
    assert rows == [{"x": "1", "y": "a"}, {"x": "2", "y": "b"}]

def test_retries_once_on_retryable_error():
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

def test_raises_after_second_failure():
    client = MagicMock()
    client.statement_execution.execute_statement.side_effect = TimeoutError("boom")
    execu = SqlExecutor(client, warehouse_id="wh1")
    with pytest.raises(SqlError):
        execu.query("SELECT 1", params={})
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_sql_exec.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `sql_exec.py`**

```python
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
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_sql_exec.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/sql_exec.py tests/test_sql_exec.py
git commit -m "$(cat <<'EOF'
Add SqlExecutor wrapper with one-shot retry

Co-authored-by: Isaac
EOF
)"
```

---

### Task 5: Auth + workspace client

**Files:**
- Create: `databricks_finops_dashboard/auth.py`
- Create: `tests/test_auth.py`

- [ ] **Step 1: Write the test**

```python
from unittest.mock import patch
from databricks_finops_dashboard.auth import build_client, AuthError
import pytest

def test_builds_client_for_profile():
    with patch("databricks_finops_dashboard.auth.WorkspaceClient") as mock:
        mock.return_value.current_user.me.return_value.user_name = "u@example.com"
        client = build_client(profile="prod")
        mock.assert_called_once_with(profile="prod")
        assert client is mock.return_value

def test_raises_on_missing_profile():
    with patch("databricks_finops_dashboard.auth.WorkspaceClient", side_effect=Exception("no profile")):
        with pytest.raises(AuthError):
            build_client(profile="missing")
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_auth.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `auth.py`**

```python
"""Build a Databricks WorkspaceClient from a CLI profile."""
from __future__ import annotations

from typing import Any

from databricks.sdk import WorkspaceClient


class AuthError(RuntimeError):
    pass


def build_client(profile: str | None = None) -> Any:
    try:
        client = WorkspaceClient(profile=profile) if profile else WorkspaceClient()
        # Touch the API so misconfiguration surfaces early
        client.current_user.me()
        return client
    except Exception as e:
        raise AuthError(
            f"Could not authenticate with Databricks profile {profile!r}. "
            f"Run `databricks configure` or set DATABRICKS_HOST/DATABRICKS_TOKEN. "
            f"Underlying error: {e}"
        ) from e
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_auth.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/auth.py tests/test_auth.py
git commit -m "$(cat <<'EOF'
Add auth module wrapping WorkspaceClient

Co-authored-by: Isaac
EOF
)"
```

---

### Task 6: Warehouse listing and interactive picker

**Files:**
- Create: `databricks_finops_dashboard/warehouse.py`
- Create: `tests/test_warehouse.py`

- [ ] **Step 1: Write the test**

```python
from unittest.mock import MagicMock, patch
import pytest
from databricks_finops_dashboard.warehouse import (
    list_warehouses, pick_warehouse_interactive, validate_warehouse, WarehouseError,
)

def _mk(id_: str, name: str, state: str = "RUNNING", serverless: bool = True):
    wh = MagicMock()
    wh.id = id_
    wh.name = name
    wh.state.value = state
    wh.enable_serverless_compute = serverless
    return wh

def test_list_filters_and_sorts():
    client = MagicMock()
    client.warehouses.list.return_value = [
        _mk("2", "zeta"), _mk("1", "alpha"), _mk("3", "stopped", state="STOPPED"),
    ]
    out = list_warehouses(client, running_only=True)
    assert [w.id for w in out] == ["1", "2"]

def test_picker_prompts_and_returns_id():
    client = MagicMock()
    warehouses = [_mk("1", "alpha"), _mk("2", "beta")]
    with patch("builtins.input", return_value="2"):
        picked = pick_warehouse_interactive(warehouses)
    assert picked == "2"

def test_picker_rejects_invalid_choice():
    warehouses = [_mk("1", "a")]
    with patch("builtins.input", return_value="99"), pytest.raises(WarehouseError):
        pick_warehouse_interactive(warehouses)

def test_validate_accepts_running_warehouse():
    client = MagicMock()
    client.warehouses.get.return_value = _mk("1", "a", state="RUNNING")
    validate_warehouse(client, "1")  # no raise

def test_validate_rejects_missing():
    client = MagicMock()
    client.warehouses.get.side_effect = Exception("not found")
    with pytest.raises(WarehouseError):
        validate_warehouse(client, "bogus")
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_warehouse.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `warehouse.py`**

```python
"""List, pick, and validate SQL warehouses."""
from __future__ import annotations

from typing import Any


class WarehouseError(RuntimeError):
    pass


def list_warehouses(client: Any, running_only: bool = False) -> list[Any]:
    whs = list(client.warehouses.list())
    if running_only:
        whs = [w for w in whs if w.state.value == "RUNNING"]
    whs.sort(key=lambda w: (w.name or "").lower())
    return whs


def pick_warehouse_interactive(warehouses: list[Any]) -> str:
    if not warehouses:
        raise WarehouseError("No warehouses available to pick from.")
    print("Available SQL warehouses:")
    for i, w in enumerate(warehouses, 1):
        serverless = "serverless" if getattr(w, "enable_serverless_compute", False) else "classic"
        print(f"  [{i}] {w.name} ({serverless}, state={w.state.value}, id={w.id})")
    choice = input("Pick one by number: ").strip()
    try:
        idx = int(choice) - 1
        if idx < 0 or idx >= len(warehouses):
            raise ValueError
    except ValueError as e:
        raise WarehouseError(f"Invalid choice: {choice!r}") from e
    return warehouses[idx].id


def validate_warehouse(client: Any, warehouse_id: str) -> None:
    try:
        client.warehouses.get(id=warehouse_id)
    except Exception as e:
        raise WarehouseError(
            f"Warehouse {warehouse_id!r} not accessible: {e}"
        ) from e
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_warehouse.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/warehouse.py tests/test_warehouse.py
git commit -m "$(cat <<'EOF'
Add warehouse listing, interactive picker, validator

Co-authored-by: Isaac
EOF
)"
```

---

### Task 7: Pricing source probe

**Files:**
- Create: `databricks_finops_dashboard/pricing.py`
- Create: `tests/test_pricing.py`

- [ ] **Step 1: Write the test**

```python
from unittest.mock import MagicMock
from databricks_finops_dashboard.pricing import resolve_pricing_source

def test_uses_account_prices_when_available():
    execu = MagicMock()
    execu.query.return_value = [{"c": 1}]
    source, table = resolve_pricing_source(execu, override="auto")
    assert source == "account"
    assert table == "system.billing.account_prices"

def test_falls_back_to_list_prices_on_empty():
    execu = MagicMock()
    execu.query.return_value = [{"c": 0}]
    source, _ = resolve_pricing_source(execu, override="auto")
    assert source == "list"

def test_falls_back_on_error():
    execu = MagicMock()
    execu.query.side_effect = Exception("no perm")
    source, _ = resolve_pricing_source(execu, override="auto")
    assert source == "list"

def test_override_account_skips_probe():
    execu = MagicMock()
    source, table = resolve_pricing_source(execu, override="account")
    assert source == "account"
    execu.query.assert_not_called()

def test_override_list_skips_probe():
    execu = MagicMock()
    source, table = resolve_pricing_source(execu, override="list")
    assert source == "list"
    assert table == "system.billing.list_prices"
    execu.query.assert_not_called()
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_pricing.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `pricing.py`**

```python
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


def resolve_pricing_source(
    execu: SqlExecutor, override: str = "auto"
) -> tuple[PricingSource, str]:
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
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_pricing.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/pricing.py tests/test_pricing.py
git commit -m "$(cat <<'EOF'
Add pricing-source resolver (account_prices probe with list_prices fallback)

Co-authored-by: Isaac
EOF
)"
```

---

## Phase 2 — SQL templates

### Task 8: Schema verification scratchpad

**Goal:** Before writing any SQL, confirm the actual column names and nested-struct paths we plan to use. Avoids writing queries against phantom columns.

**Files:**
- Create: `docs/superpowers/notes/2026-04-17-system-tables-schema.md`

- [ ] **Step 1: Fetch the schemas**

Use WebFetch on these docs (one at a time). Verified URLs as of 2026-04-17:
- `https://docs.databricks.com/aws/en/admin/system-tables/billing` — `system.billing.usage` only
- `https://docs.databricks.com/aws/en/admin/system-tables/pricing` — `system.billing.list_prices`
- `system.billing.account_prices` — NOT in public docs; probe at runtime, assume schema-compatible with `list_prices`
- `system.billing.budget_policy` — NOT in public docs; needs a spike (see Open edges in spec)
- `https://docs.databricks.com/aws/en/admin/system-tables/compute` — `system.compute.clusters`, `node_types`, `node_timeline`
- `https://docs.databricks.com/aws/en/admin/system-tables/warehouses` — `system.compute.warehouses`
- `https://docs.databricks.com/aws/en/admin/system-tables/jobs` — `system.lakeflow.jobs`, `job_run_timeline`, `pipelines`
- `https://docs.databricks.com/aws/en/admin/system-tables/query-history` — `system.query.history`
- `https://docs.databricks.com/aws/en/ai-gateway/configure-ai-gateway-endpoints` — `system.serving.served_entities`, `endpoint_usage` (under "usage-schema" anchor)
- `https://docs.databricks.com/aws/en/admin/system-tables/workspaces` — `system.access.workspaces_latest`

- [ ] **Step 2: Record findings**

Write a short markdown file (`docs/superpowers/notes/2026-04-17-system-tables-schema.md`) capturing, for each table we'll use: the table path, the columns we rely on, and any struct-path details (e.g., the actual shape of `pricing` on `list_prices` / `account_prices`). Keep it terse — this is a working note, not user docs.

- [ ] **Step 3: Reconcile with spec**

If any column name in the spec differs (e.g. `pricing.default` turns out to be `pricing['default']` or `pricing.usd`), open an edit on the spec file to correct it. Commit the spec correction separately from the note.

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/notes/
git commit -m "$(cat <<'EOF'
Record verified system-table schemas for FinOps queries

Co-authored-by: Isaac
EOF
)"
```

If the spec was corrected:

```bash
git add docs/superpowers/specs/
git commit -m "$(cat <<'EOF'
Correct column references in spec after schema verification

Co-authored-by: Isaac
EOF
)"
```

---

### Task 9: SQL template loader

**Files:**
- Create: `databricks_finops_dashboard/queries/__init__.py`
- Create: `databricks_finops_dashboard/queries/loader.py`
- Create: `tests/test_queries_loader.py`
- Create: `databricks_finops_dashboard/queries/_example.sql` (for the test)

- [ ] **Step 1: Write the test**

```python
from databricks_finops_dashboard.queries.loader import render_query, QueryError
import pytest

def test_renders_with_price_table():
    sql = render_query("_example", {"price_table": "system.billing.list_prices"})
    assert "system.billing.list_prices" in sql
    assert "{price_table}" not in sql

def test_rejects_unknown_price_table():
    with pytest.raises(QueryError):
        render_query("_example", {"price_table": "evil; DROP TABLE foo"})

def test_rejects_missing_template():
    with pytest.raises(QueryError):
        render_query("nope", {})

def test_substitutes_group_select_and_group_by():
    sql = render_query("_example", {
        "price_table": "system.billing.list_prices",
        "group_select": "workspace_id, product",
        "group_by": "workspace_id, product",
    })
    assert "{group_select}" not in sql
    assert "{group_by}" not in sql
    assert "workspace_id, product" in sql

def test_rejects_group_select_not_in_allowlist():
    with pytest.raises(QueryError):
        render_query("_example", {
            "price_table": "system.billing.list_prices",
            "group_select": "foo; DROP TABLE bar",
            "group_by": "foo",
        })

def test_substitutes_tag_key_into_group():
    # For --group-by tag:team, caller passes the fully-formed group strings
    # produced by filters.group_by_substitutions (which validates the key).
    sql = render_query("_example", {
        "price_table": "system.billing.list_prices",
        "group_select": "custom_tags['team'] AS tag_value",
        "group_by": "custom_tags['team']",
    })
    assert "custom_tags['team']" in sql

def test_substitutes_workspace_and_tag_filters():
    sql = render_query("_example", {
        "price_table": "system.billing.list_prices",
        "workspace_filter": "AND u.workspace_id IN (:ws_0, :ws_1)",
        "tag_filter": "AND custom_tags['team'] = :tag_team",
    })
    assert "{workspace_filter}" not in sql
    assert "{tag_filter}" not in sql
    assert "AND u.workspace_id IN (:ws_0, :ws_1)" in sql

def test_empty_filter_fragments_leave_blanks():
    sql = render_query("_example", {
        "price_table": "system.billing.list_prices",
        "workspace_filter": "",
        "tag_filter": "",
    })
    assert "{workspace_filter}" not in sql
    assert "{tag_filter}" not in sql
```

Create `_example.sql`:

```sql
SELECT {group_select}
FROM {price_table}
WHERE 1=1
  {workspace_filter}
  {tag_filter}
GROUP BY {group_by}
```

Any placeholder not passed in `substitutions` must still be rendered (unsubstituted placeholders cause a query error at runtime). The loader handles this by making each placeholder optional: if the caller passes it, validate and substitute; if not, leave it alone. Tests that don't exercise a placeholder use a template (like the earliest `test_renders_with_price_table`) that doesn't include it.

Note: the earlier `_example.sql` expected `SELECT 1 FROM {price_table}` — that smaller template is no longer adequate for the expanded test coverage. Use the expanded form above instead; the old test becomes `test_renders_with_price_table` which asserts `{price_table}` gets replaced but doesn't care about other placeholders still being present.

Update `test_renders_with_price_table` accordingly:

```python
def test_renders_with_price_table():
    sql = render_query("_example", {"price_table": "system.billing.list_prices"})
    assert "system.billing.list_prices" in sql
    assert "{price_table}" not in sql
    # Other placeholders still there — that's fine; each test scopes its own subs.
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_queries_loader.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement loader**

```python
"""Load .sql templates from the queries directory and perform tiny identifier substitution.

Scope of substitution is intentionally minimal: a fixed set of identifier-shaped
placeholders (`{price_table}`, `{group_select}`, `{group_by}`, `{workspace_filter}`,
`{tag_filter}`). All VALUES go through the Statement Execution API as named bind
parameters — never string substitution. Filter fragments come from `filters.py`,
which enforces the shape (values → named binds, identifier keys → regex-validated).
"""
from __future__ import annotations

import re
from importlib import resources


class QueryError(RuntimeError):
    pass


ALLOWED_PRICE_TABLES = {
    "system.billing.account_prices",
    "system.billing.list_prices",
}

# Static group-by specs. Dynamic tag-key variants are validated structurally below.
ALLOWED_GROUP_SELECT = {
    "workspace_id, product",
    "workspace_id",
    "product",
    "sku_name",
}
ALLOWED_GROUP_BY = {
    "workspace_id, product",
    "workspace_id",
    "product",
    "sku_name",
}

# Accepted dynamic forms:
#   group_select: "custom_tags['<key>'] AS tag_value"
#   group_by:     "custom_tags['<key>']"
_TAG_SELECT_RE = re.compile(r"^custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\] AS tag_value$")
_TAG_GROUP_RE = re.compile(r"^custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\]$")

# Filter fragments must match one of these shapes (or be empty).
# They are produced by filters.py — this is a defense-in-depth check.
_WS_FILTER_RE = re.compile(r"^AND u\.workspace_id IN \(:ws_\d+(?:, :ws_\d+)*\)$")
_TAG_FILTER_RE = re.compile(
    r"^AND custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\] = :tag_[a-zA-Z_][a-zA-Z0-9_]*"
    r"(?: AND custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\] = :tag_[a-zA-Z_][a-zA-Z0-9_]*)*$"
)


def render_query(name: str, substitutions: dict[str, str]) -> str:
    try:
        text = (resources.files(__package__) / f"{name}.sql").read_text()
    except FileNotFoundError as e:
        raise QueryError(f"No SQL template {name!r}") from e

    if (pt := substitutions.get("price_table")) is not None:
        if pt not in ALLOWED_PRICE_TABLES:
            raise QueryError(f"Disallowed price_table identifier: {pt!r}")
        text = text.replace("{price_table}", pt)

    if (gs := substitutions.get("group_select")) is not None:
        if gs not in ALLOWED_GROUP_SELECT and not _TAG_SELECT_RE.match(gs):
            raise QueryError(f"Disallowed group_select: {gs!r}")
        text = text.replace("{group_select}", gs)

    if (gb := substitutions.get("group_by")) is not None:
        if gb not in ALLOWED_GROUP_BY and not _TAG_GROUP_RE.match(gb):
            raise QueryError(f"Disallowed group_by: {gb!r}")
        text = text.replace("{group_by}", gb)

    if (wf := substitutions.get("workspace_filter")) is not None:
        if wf and not _WS_FILTER_RE.match(wf):
            raise QueryError(f"Malformed workspace_filter: {wf!r}")
        text = text.replace("{workspace_filter}", wf)

    if (tf := substitutions.get("tag_filter")) is not None:
        if tf and not _TAG_FILTER_RE.match(tf):
            raise QueryError(f"Malformed tag_filter: {tf!r}")
        text = text.replace("{tag_filter}", tf)

    return text
```

Note: `queries/__init__.py` stays empty — it's just a package marker so `importlib.resources` works.

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_queries_loader.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/queries/ tests/test_queries_loader.py
git commit -m "$(cat <<'EOF'
Add SQL template loader with allowlisted identifier substitution

Co-authored-by: Isaac
EOF
)"
```

---

### Task 9b: Filter fragment builders + group-by spec

Builds the safe SQL fragments and bind dicts that get substituted into cost/trend queries for `--workspaces`, `--tag key=value`, and `--group-by`. Keeping this logic in one module makes it easy to reason about what user input reaches the template string vs. what goes through named binds.

**Files:**
- Create: `databricks_finops_dashboard/filters.py`
- Create: `tests/test_filters.py`

- [ ] **Step 1: Write the test**

```python
import pytest
from databricks_finops_dashboard.filters import (
    build_workspace_filter, build_tag_filter, group_by_substitutions, FilterError,
)

def test_workspace_filter_empty_when_none():
    frag, binds = build_workspace_filter(None)
    assert frag == ""
    assert binds == {}

def test_workspace_filter_empty_when_empty_list():
    frag, binds = build_workspace_filter([])
    assert frag == ""
    assert binds == {}

def test_workspace_filter_builds_in_list():
    frag, binds = build_workspace_filter(["123", "456"])
    assert frag == "AND u.workspace_id IN (:ws_0, :ws_1)"
    assert binds == {"ws_0": "123", "ws_1": "456"}

def test_workspace_filter_rejects_non_digit_ids():
    # workspace IDs come from the workspaces_latest lookup, but defense in depth.
    with pytest.raises(FilterError):
        build_workspace_filter(["123; DROP"])

def test_tag_filter_empty_when_none():
    frag, binds = build_tag_filter(None)
    assert frag == ""
    assert binds == {}

def test_tag_filter_single_key():
    frag, binds = build_tag_filter({"team": "data"})
    assert frag == "AND custom_tags['team'] = :tag_team"
    assert binds == {"tag_team": "data"}

def test_tag_filter_multiple_keys_sorted():
    # Order is stable (sorted by key) so snapshot/test outputs are deterministic.
    frag, binds = build_tag_filter({"team": "data", "env": "prod"})
    assert frag == "AND custom_tags['env'] = :tag_env AND custom_tags['team'] = :tag_team"
    assert binds == {"tag_env": "prod", "tag_team": "data"}

def test_tag_filter_rejects_bad_key():
    with pytest.raises(FilterError):
        build_tag_filter({"bad key": "data"})  # space in key
    with pytest.raises(FilterError):
        build_tag_filter({"'; DROP": "data"})

def test_group_by_default_when_none():
    subs = group_by_substitutions(None)
    assert subs["group_select"] == "workspace_id, product"
    assert subs["group_by"] == "workspace_id, product"

@pytest.mark.parametrize("flag,expected_select,expected_group", [
    ("workspace", "workspace_id", "workspace_id"),
    ("product", "product", "product"),
    ("sku", "sku_name", "sku_name"),
])
def test_group_by_single_dim(flag, expected_select, expected_group):
    subs = group_by_substitutions(flag)
    assert subs["group_select"] == expected_select
    assert subs["group_by"] == expected_group

def test_group_by_tag_validates_key():
    subs = group_by_substitutions("tag:team")
    assert subs["group_select"] == "custom_tags['team'] AS tag_value"
    assert subs["group_by"] == "custom_tags['team']"

def test_group_by_tag_rejects_bad_key():
    with pytest.raises(FilterError):
        group_by_substitutions("tag:bad key")
    with pytest.raises(FilterError):
        group_by_substitutions("tag:'; DROP")

def test_group_by_rejects_unknown_flag():
    with pytest.raises(FilterError):
        group_by_substitutions("workspaces")  # typo, not in allowlist
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_filters.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `filters.py`**

```python
"""Build SQL filter fragments + bind dicts from user inputs.

All user input that would otherwise be string-substituted into SQL is handled here:
- workspace IDs → named binds inside a fixed-shape IN fragment
- tag keys → regex-validated, substituted literally; tag values → named binds
- --group-by → allowlisted pair of (group_select, group_by) substitutions

The loader validates fragment shapes again as defense in depth, but the invariants
are enforced here.
"""
from __future__ import annotations

import re


class FilterError(ValueError):
    pass


_ID_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_\-]{0,127}$")
_WS_ID_RE = re.compile(r"^[a-zA-Z0-9_\-]+$")  # digits/letters/underscore/dash only


def build_workspace_filter(
    workspace_ids: list[str] | None,
) -> tuple[str, dict[str, str]]:
    if not workspace_ids:
        return "", {}
    for wid in workspace_ids:
        if not _WS_ID_RE.match(wid):
            raise FilterError(f"Invalid workspace id: {wid!r}")
    binds = {f"ws_{i}": wid for i, wid in enumerate(workspace_ids)}
    placeholders = ", ".join(f":ws_{i}" for i in range(len(workspace_ids)))
    return f"AND u.workspace_id IN ({placeholders})", binds


def build_tag_filter(
    tags: dict[str, str] | None,
) -> tuple[str, dict[str, str]]:
    if not tags:
        return "", {}
    for k in tags:
        if not _ID_RE.match(k):
            raise FilterError(f"Invalid tag key: {k!r}")
    predicates = []
    binds: dict[str, str] = {}
    seen_binds: set[str] = set()
    for k in sorted(tags):
        bind = "tag_" + k.replace("-", "_")
        if bind in seen_binds:
            raise FilterError(
                f"Tag key {k!r} collides with another key after bind-name normalization"
            )
        seen_binds.add(bind)
        predicates.append(f"custom_tags['{k}'] = :{bind}")
        binds[bind] = tags[k]
    return "AND " + " AND ".join(predicates), binds


**Note on hyphen sanitization:** While `_ID_RE` allows hyphens in tag keys (e.g., `team-a`), the loader's `_TAG_FILTER_RE` restricts bind names to `[a-zA-Z_][a-zA-Z0-9_]*` (no hyphens). We sanitize hyphens to underscores in the bind name but keep them intact in the `custom_tags['<key>']` reference, which the loader accepts. We also detect collisions (e.g., `team-a` and `team_a` both mapping to `tag_team_a`) and reject them rather than silently overwriting.

_STATIC_GROUP_BY = {
    None: ("workspace_id, product", "workspace_id, product"),
    "workspace": ("workspace_id", "workspace_id"),
    "product": ("product", "product"),
    "sku": ("sku_name", "sku_name"),
}


def group_by_substitutions(flag: str | None) -> dict[str, str]:
    """Return {group_select, group_by} substitutions for a --group-by value."""
    if flag in _STATIC_GROUP_BY:
        sel, grp = _STATIC_GROUP_BY[flag]
        return {"group_select": sel, "group_by": grp}
    if flag and flag.startswith("tag:"):
        key = flag[len("tag:"):]
        if not _ID_RE.match(key):
            raise FilterError(f"Invalid tag key in --group-by: {key!r}")
        return {
            "group_select": f"custom_tags['{key}'] AS tag_value",
            "group_by": f"custom_tags['{key}']",
        }
    raise FilterError(f"Unknown --group-by value: {flag!r}")
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_filters.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/filters.py tests/test_filters.py
git commit -m "$(cat <<'EOF'
Add filter-fragment builders for --workspaces, --tag, --group-by

Co-authored-by: Isaac
EOF
)"
```

---

### Task 10: Cost-summary SQL template (with snapshot test)

**Files:**
- Create: `databricks_finops_dashboard/queries/cost_summary.sql`
- Create: `tests/queries/test_cost_summary_snapshot.py`
- Create: `tests/queries/snapshots/` (snapshot files generated)

- [ ] **Step 1: Write the SQL template**

The template is one file shared across all `--group-by` variants (spec §"--group-by variants"). Placeholders: `{price_table}`, `{group_select}`, `{group_by}`, `{workspace_filter}`, `{tag_filter}`.

```sql
-- Cost summary: current vs previous period, grouped per --group-by.
-- Identifier placeholders are substituted by queries/loader.py; filters come
-- from filters.py; values go through named bind parameters.
WITH priced_usage AS (
  SELECT
    u.account_id,
    u.workspace_id,
    u.billing_origin_product AS product,
    u.sku_name,
    u.usage_date,
    u.custom_tags,
    u.usage_quantity,
    u.usage_quantity * p.pricing.default AS cost
  FROM system.billing.usage u
  INNER JOIN {price_table} p
    ON u.cloud = p.cloud
    AND u.sku_name = p.sku_name
    AND u.usage_start_time >= p.price_start_time
    AND (u.usage_end_time <= p.price_end_time OR p.price_end_time IS NULL)
  WHERE u.usage_date BETWEEN :start_date AND :end_date
    {workspace_filter}
    {tag_filter}
)
SELECT
  {group_select},
  SUM(CASE WHEN usage_date BETWEEN :curr_start AND :curr_end THEN cost END) AS current_cost,
  SUM(CASE WHEN usage_date BETWEEN :prev_start AND :prev_end THEN cost END) AS previous_cost
FROM priced_usage
GROUP BY {group_by}
```

Refine column names if Task 8 revealed differences.

- [ ] **Step 2: Write the snapshot test**

Cover the default shape plus each `--group-by` variant plus filter fragments, so a regression in any substitution path is caught.

```python
import pytest
from databricks_finops_dashboard.queries.loader import render_query

CASES = [
    ("cost_summary__default", {
        "price_table": "system.billing.list_prices",
        "group_select": "workspace_id, product",
        "group_by": "workspace_id, product",
        "workspace_filter": "",
        "tag_filter": "",
    }),
    ("cost_summary__groupby_workspace", {
        "price_table": "system.billing.list_prices",
        "group_select": "workspace_id",
        "group_by": "workspace_id",
        "workspace_filter": "",
        "tag_filter": "",
    }),
    ("cost_summary__groupby_sku", {
        "price_table": "system.billing.list_prices",
        "group_select": "sku_name",
        "group_by": "sku_name",
        "workspace_filter": "",
        "tag_filter": "",
    }),
    ("cost_summary__groupby_tag_team", {
        "price_table": "system.billing.list_prices",
        "group_select": "custom_tags['team'] AS tag_value",
        "group_by": "custom_tags['team']",
        "workspace_filter": "",
        "tag_filter": "",
    }),
    ("cost_summary__with_workspace_filter", {
        "price_table": "system.billing.list_prices",
        "group_select": "workspace_id, product",
        "group_by": "workspace_id, product",
        "workspace_filter": "AND u.workspace_id IN (:ws_0, :ws_1)",
        "tag_filter": "",
    }),
    ("cost_summary__with_tag_filter", {
        "price_table": "system.billing.list_prices",
        "group_select": "workspace_id, product",
        "group_by": "workspace_id, product",
        "workspace_filter": "",
        "tag_filter": "AND custom_tags['team'] = :tag_team",
    }),
    ("cost_summary__account_prices", {
        "price_table": "system.billing.account_prices",
        "group_select": "workspace_id, product",
        "group_by": "workspace_id, product",
        "workspace_filter": "",
        "tag_filter": "",
    }),
]

@pytest.mark.parametrize("snap_name,subs", CASES)
def test_cost_summary_snapshot(snap_name, subs, snapshot):
    sql = render_query("cost_summary", subs)
    snapshot.snapshot_dir = "tests/queries/snapshots"
    snapshot.assert_match(sql, f"{snap_name}.sql")
```

- [ ] **Step 3: Run test — generate snapshots**

Run: `uv run pytest tests/queries/test_cost_summary_snapshot.py --snapshot-update -v`
Expected: PASS (snapshot files created — review each for sanity).

- [ ] **Step 4: Run test — verify stable**

Run: `uv run pytest tests/queries/test_cost_summary_snapshot.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/queries/cost_summary.sql tests/queries/
git commit -m "$(cat <<'EOF'
Add cost_summary.sql with snapshot tests for all --group-by variants

Co-authored-by: Isaac
EOF
)"
```

---

### Task 11: Remaining SQL templates (trend, budget, workspace lookup)

`cost_summary.sql` from Task 10 covers all `--group-by` variants — there are no separate `cost_by_product.sql` / `cost_by_workspace.sql` / `cost_by_tag.sql` files (see spec §"--group-by variants"). This task covers the remaining templates.

**Files:**
- Create: `databricks_finops_dashboard/queries/trend_monthly.sql`
- Create: `databricks_finops_dashboard/queries/budget_status.sql`
- Create: `databricks_finops_dashboard/queries/workspaces_lookup.sql`
- Extend the snapshot-test parameterization

- [ ] **Step 1: Write each SQL template**

Use shapes from the spec (§"Query design"). The cost-adjacent templates (`trend_monthly`, `budget_status`) also accept `{workspace_filter}` and `{tag_filter}` placeholders so `--workspaces` and `--tag key=value` affect them identically. `workspaces_lookup` does not — it's the lookup that _produces_ the workspace IDs.

Placeholders / binds:

- `trend_monthly`: `{price_table}`, `{workspace_filter}`, `{tag_filter}`. Binds: `:start_date`, `:end_date` (the 6-month window is derived in Python and passed as binds — no `add_months(current_date, -6)` inside the SQL, so tests stay deterministic).
- `budget_status`: `{price_table}`, `{workspace_filter}`, `{tag_filter}`. Binds: `:today`, `:start_date`, `:end_date`. **!! `system.billing.budget_policy` is not in the public docs (verified 2026-04-17). Before writing `budget_status.sql`, run a spike to confirm the table exists (or re-shape around `usage_metadata.budget_policy_id` + Budget Policy REST API). See `docs/superpowers/notes/2026-04-17-system-tables-schema.md`.**
- `workspaces_lookup`: no placeholders, no binds. Returns `workspace_id`, `workspace_name` from `system.access.workspaces_latest`.

Example `trend_monthly.sql`:

```sql
WITH priced_usage AS (
  SELECT
    u.workspace_id,
    u.billing_origin_product AS product,
    u.usage_date,
    u.custom_tags,
    u.usage_quantity * p.pricing.default AS cost
  FROM system.billing.usage u
  INNER JOIN {price_table} p
    ON u.cloud = p.cloud
    AND u.sku_name = p.sku_name
    AND u.usage_start_time >= p.price_start_time
    AND (u.usage_end_time <= p.price_end_time OR p.price_end_time IS NULL)
  WHERE u.usage_date BETWEEN :start_date AND :end_date
    {workspace_filter}
    {tag_filter}
)
SELECT date_trunc('MONTH', usage_date) AS month, SUM(cost) AS monthly_cost
FROM priced_usage
GROUP BY 1
ORDER BY 1
```

- [ ] **Step 2: Write snapshot tests**

One snapshot test per template with parameter variants covering empty filters and filter-populated forms.

```python
import pytest
from databricks_finops_dashboard.queries.loader import render_query

SPEC = [
    ("trend_monthly__default", "trend_monthly", {
        "price_table": "system.billing.list_prices",
        "workspace_filter": "",
        "tag_filter": "",
    }),
    ("trend_monthly__with_filters", "trend_monthly", {
        "price_table": "system.billing.list_prices",
        "workspace_filter": "AND u.workspace_id IN (:ws_0)",
        "tag_filter": "AND custom_tags['team'] = :tag_team",
    }),
    ("budget_status__default", "budget_status", {
        "price_table": "system.billing.list_prices",
        "workspace_filter": "",
        "tag_filter": "",
    }),
    ("workspaces_lookup", "workspaces_lookup", {}),
]

@pytest.mark.parametrize("snap_name,template,subs", SPEC)
def test_snapshot(snap_name, template, subs, snapshot):
    sql = render_query(template, subs)
    snapshot.snapshot_dir = "tests/queries/snapshots"
    snapshot.assert_match(sql, f"{snap_name}.sql")
```

- [ ] **Step 3: Generate snapshots**

Run: `uv run pytest tests/queries/ --snapshot-update -v`
Review the generated `.sql` files under `tests/queries/snapshots/` for sanity.

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/queries/ -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/queries/ tests/queries/
git commit -m "$(cat <<'EOF'
Add trend / budget / workspace-lookup SQL templates with snapshots

Co-authored-by: Isaac
EOF
)"
```

---

### Task 12: Audit SQL templates

**Files:**
- Create: `databricks_finops_dashboard/queries/audit_cost_spikes.sql`
- Create: `databricks_finops_dashboard/queries/audit_idle_warehouses.sql`
- Create: `databricks_finops_dashboard/queries/audit_zero_traffic_serving.sql`
- Create: `databricks_finops_dashboard/queries/audit_photon_eligible.sql`
- Create: `databricks_finops_dashboard/queries/audit_failed_jobs.sql`
- Extend snapshot parameterization in `tests/queries/`

- [ ] **Step 1: Write each audit template**

Shapes from spec §"Audit — cost spikes" and §"Other audit queries". Binds:

- `audit_cost_spikes`: `:threshold`, `:start_date`, `:end_date`.
- `audit_idle_warehouses`: `:start_date`, `:end_date`, `:min_uptime_hours`, `:max_queries`.
- `audit_zero_traffic_serving`: `:lookback_days`.
- `audit_photon_eligible`: `:start_date`, `:end_date`.
- `audit_failed_jobs`: `:start_date`, `:end_date`.

For each: if schema from Task 8 differs from the sketch, adjust the template and call it out in the commit.

- [ ] **Step 2: Add snapshot cases**

Extend the `SPEC` list in the snapshot test to include all five.

- [ ] **Step 3: Generate snapshots**

Run: `uv run pytest tests/queries/ --snapshot-update -v`
Review each generated snapshot.

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/queries/ -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/queries/audit_*.sql tests/queries/
git commit -m "$(cat <<'EOF'
Add audit SQL templates (cost spikes, idle warehouses, zero-traffic serving, photon, failed jobs)

Co-authored-by: Isaac
EOF
)"
```

---

## Phase 3 — Views (data layer)

### Task 13: Date window helper

**Files:**
- Create: `databricks_finops_dashboard/windows.py`
- Create: `tests/test_windows.py`

- [ ] **Step 1: Write the test**

```python
from datetime import date
from databricks_finops_dashboard.windows import derive_windows

def test_integer_days():
    curr_start, curr_end, prev_start, prev_end = derive_windows(30, today=date(2026, 4, 17))
    assert curr_end == date(2026, 4, 17)
    assert curr_start == date(2026, 3, 19)
    assert prev_end == date(2026, 3, 18)
    assert prev_start == date(2026, 2, 17)

def test_last_month():
    curr_start, curr_end, prev_start, prev_end = derive_windows("last-month", today=date(2026, 4, 17))
    assert curr_start == date(2026, 3, 1)
    assert curr_end == date(2026, 3, 31)
    assert prev_start == date(2026, 2, 1)
    assert prev_end == date(2026, 2, 28)

def test_default_is_30_days():
    w = derive_windows(None, today=date(2026, 4, 17))
    assert (w[1] - w[0]).days == 29  # inclusive 30-day window
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_windows.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `windows.py`**

```python
"""Derive (curr_start, curr_end, prev_start, prev_end) from --time-range."""
from __future__ import annotations

import calendar
from datetime import date, timedelta


def derive_windows(
    time_range: int | str | None, today: date | None = None
) -> tuple[date, date, date, date]:
    today = today or date.today()
    if time_range is None:
        time_range = 30
    if isinstance(time_range, str) and time_range.lower() == "last-month":
        # First day of last month
        first_of_this = today.replace(day=1)
        last_month_end = first_of_this - timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)
        prev_end = last_month_start - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
        return (last_month_start, last_month_end, prev_start, prev_end)
    days = int(time_range)
    curr_end = today
    curr_start = today - timedelta(days=days - 1)
    prev_end = curr_start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)
    return (curr_start, curr_end, prev_start, prev_end)
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_windows.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/windows.py tests/test_windows.py
git commit -m "$(cat <<'EOF'
Add --time-range window derivation helper

Co-authored-by: Isaac
EOF
)"
```

---

### Task 14: Cost view

**Files:**
- Create: `databricks_finops_dashboard/views/__init__.py`
- Create: `databricks_finops_dashboard/views/cost.py`
- Create: `tests/views/test_cost.py`

- [ ] **Step 1: Write the test**

```python
from unittest.mock import MagicMock
from databricks_finops_dashboard.views.cost import build_cost_rows, build_budget_rows

def test_default_cost_rows_attach_workspace_names_and_pct_change():
    execu = MagicMock()
    # First call: cost_summary; second: workspaces_lookup
    execu.query.side_effect = [
        [
            {"workspace_id": "1", "product": "JOBS", "current_cost": "100.0", "previous_cost": "80.0"},
            {"workspace_id": "2", "product": "SQL", "current_cost": "50.0", "previous_cost": None},
        ],
        [
            {"workspace_id": "1", "workspace_name": "prod"},
            {"workspace_id": "2", "workspace_name": "dev"},
        ],
    ]
    rows = build_cost_rows(
        execu, price_table="system.billing.list_prices",
        curr_start="2026-03-19", curr_end="2026-04-17",
        prev_start="2026-02-17", prev_end="2026-03-18",
        start_date="2026-02-17", end_date="2026-04-17",
        group_by=None, workspace_ids=None, tag_filters=None,
    )
    assert rows[0]["dimensions"] == {"workspace_id": "1", "product": "JOBS"}
    assert rows[0]["display_name"] == "prod"
    assert rows[0]["pct_change"] == 25.0
    assert rows[1]["pct_change"] is None  # prev_cost missing


def test_groupby_sku_returns_single_dim_rows():
    execu = MagicMock()
    execu.query.side_effect = [
        [{"sku_name": "STANDARD_DBU", "current_cost": "200.0", "previous_cost": "160.0"}],
        [],  # workspaces_lookup still queried but unused here
    ]
    rows = build_cost_rows(
        execu, price_table="system.billing.list_prices",
        curr_start="x", curr_end="y", prev_start="a", prev_end="b",
        start_date="a", end_date="y",
        group_by="sku", workspace_ids=None, tag_filters=None,
    )
    assert rows[0]["dimensions"] == {"sku_name": "STANDARD_DBU"}
    assert rows[0]["display_name"] is None
    assert rows[0]["pct_change"] == 25.0


def test_groupby_tag_returns_tag_value_rows():
    execu = MagicMock()
    execu.query.side_effect = [
        [{"tag_value": "data", "current_cost": "100.0", "previous_cost": "80.0"}],
        [],
    ]
    rows = build_cost_rows(
        execu, price_table="system.billing.list_prices",
        curr_start="x", curr_end="y", prev_start="a", prev_end="b",
        start_date="a", end_date="y",
        group_by="tag:team", workspace_ids=None, tag_filters=None,
    )
    assert rows[0]["dimensions"] == {"tag_value": "data"}


def test_workspace_ids_flow_as_named_binds():
    execu = MagicMock()
    execu.query.side_effect = [[], []]
    build_cost_rows(
        execu, price_table="system.billing.list_prices",
        curr_start="x", curr_end="y", prev_start="a", prev_end="b",
        start_date="a", end_date="y",
        group_by=None, workspace_ids=["123", "456"], tag_filters=None,
    )
    # First positional: sql; kwargs["params"] must include ws_0/ws_1 binds
    call = execu.query.call_args_list[0]
    assert call.kwargs["params"]["ws_0"] == "123"
    assert call.kwargs["params"]["ws_1"] == "456"
    assert "AND u.workspace_id IN (:ws_0, :ws_1)" in call.args[0]


def test_tag_filters_flow_as_named_binds():
    execu = MagicMock()
    execu.query.side_effect = [[], []]
    build_cost_rows(
        execu, price_table="system.billing.list_prices",
        curr_start="x", curr_end="y", prev_start="a", prev_end="b",
        start_date="a", end_date="y",
        group_by=None, workspace_ids=None, tag_filters={"team": "data"},
    )
    call = execu.query.call_args_list[0]
    assert call.kwargs["params"]["tag_team"] == "data"
    assert "custom_tags['team'] = :tag_team" in call.args[0]


def test_budget_rows_pass_through():
    execu = MagicMock()
    execu.query.return_value = [
        {"policy_id": "pol-abc", "period_cost": "1234.5"},
        {"policy_id": "pol-def", "period_cost": None},
    ]
    rows = build_budget_rows(
        execu, price_table="system.billing.list_prices",
        start_date="2026-04-01", end_date="2026-04-17",
        workspace_ids=None, tag_filters=None,
    )
    assert rows[0]["policy_id"] == "pol-abc"
    assert rows[0]["period_cost"] == 1234.5
    assert rows[1]["period_cost"] == 0.0  # None coerces to 0.0
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/views/test_cost.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `views/cost.py`**

```python
"""Build cost and budget rows from SQL results."""
from __future__ import annotations

from ..filters import build_tag_filter, build_workspace_filter, group_by_substitutions
from ..queries.loader import render_query
from ..sql_exec import SqlExecutor
from ..types import BudgetRow, CostRow

# Reserved output columns — everything else in the row is a grouping dimension.
_COST_COLS = {"current_cost", "previous_cost"}


def _to_float(v: object) -> float | None:
    if v is None or v == "":
        return None
    return float(v)  # type: ignore[arg-type]


def _pct_change(curr: float, prev: float | None) -> float | None:
    if prev in (None, 0):
        return None
    return (curr - prev) / prev * 100  # type: ignore[operator]


def build_cost_rows(
    execu: SqlExecutor,
    *,
    price_table: str,
    curr_start: str,
    curr_end: str,
    prev_start: str,
    prev_end: str,
    start_date: str,
    end_date: str,
    group_by: str | None,
    workspace_ids: list[str] | None,
    tag_filters: dict[str, str] | None,
) -> list[CostRow]:
    ws_frag, ws_binds = build_workspace_filter(workspace_ids)
    tag_frag, tag_binds = build_tag_filter(tag_filters)
    group_subs = group_by_substitutions(group_by)

    sql = render_query(
        "cost_summary",
        {
            "price_table": price_table,
            "workspace_filter": ws_frag,
            "tag_filter": tag_frag,
            **group_subs,
        },
    )
    params = {
        "start_date": start_date,
        "end_date": end_date,
        "curr_start": curr_start,
        "curr_end": curr_end,
        "prev_start": prev_start,
        "prev_end": prev_end,
        **ws_binds,
        **tag_binds,
    }
    raw = execu.query(sql, params=params)

    ws_sql = render_query("workspaces_lookup", {})
    ws_rows = execu.query(ws_sql, params={})
    name_by_id = {str(r["workspace_id"]): r.get("workspace_name") for r in ws_rows}

    out: list[CostRow] = []
    for r in raw:
        dims = {k: str(v) for k, v in r.items() if k not in _COST_COLS and v is not None}
        curr = _to_float(r.get("current_cost")) or 0.0
        prev = _to_float(r.get("previous_cost"))
        display = name_by_id.get(dims["workspace_id"]) if "workspace_id" in dims else None
        out.append(
            CostRow(
                dimensions=dims,
                display_name=display,
                current_cost=curr,
                previous_cost=prev if prev is not None else 0.0,
                pct_change=_pct_change(curr, prev),
            )
        )
    return out


def build_budget_rows(
    execu: SqlExecutor,
    *,
    price_table: str,
    start_date: str,
    end_date: str,
    workspace_ids: list[str] | None,
    tag_filters: dict[str, str] | None,
) -> list[BudgetRow]:
    ws_frag, ws_binds = build_workspace_filter(workspace_ids)
    tag_frag, tag_binds = build_tag_filter(tag_filters)
    sql = render_query(
        "budget_status",
        {
            "price_table": price_table,
            "workspace_filter": ws_frag,
            "tag_filter": tag_frag,
        },
    )
    raw = execu.query(
        sql,
        params={
            "start_date": start_date,
            "end_date": end_date,
            **ws_binds,
            **tag_binds,
        },
    )
    out: list[BudgetRow] = []
    for r in raw:
        out.append(
            BudgetRow(
                policy_id=str(r["policy_id"]),
                period_cost=_to_float(r.get("period_cost")) or 0.0,
            )
        )
    return out
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/views/test_cost.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/views/ tests/views/
git commit -m "$(cat <<'EOF'
Add cost view: build_cost_rows + build_budget_rows

Co-authored-by: Isaac
EOF
)"
```

---

### Task 15: Trend view

**Files:**
- Create: `databricks_finops_dashboard/views/trend.py`
- Create: `tests/views/test_trend.py`

- [ ] **Step 1: Write the test**

```python
from unittest.mock import MagicMock
from databricks_finops_dashboard.views.trend import build_trend_points

def test_formats_month_and_casts_cost():
    execu = MagicMock()
    execu.query.return_value = [
        {"month": "2025-11-01", "monthly_cost": "1200.50"},
        {"month": "2025-12-01", "monthly_cost": "1300.00"},
    ]
    pts = build_trend_points(
        execu, price_table="system.billing.list_prices",
        start_date="2025-10-01", end_date="2026-04-17",
        workspace_ids=None, tag_filters=None,
    )
    assert pts == [
        {"month": "Nov 2025", "cost": 1200.50},
        {"month": "Dec 2025", "cost": 1300.00},
    ]

def test_trend_applies_filters():
    execu = MagicMock()
    execu.query.return_value = []
    build_trend_points(
        execu, price_table="system.billing.list_prices",
        start_date="x", end_date="y",
        workspace_ids=["1"], tag_filters={"env": "prod"},
    )
    call = execu.query.call_args
    assert "AND u.workspace_id IN (:ws_0)" in call.args[0]
    assert "custom_tags['env'] = :tag_env" in call.args[0]
    assert call.kwargs["params"]["ws_0"] == "1"
    assert call.kwargs["params"]["tag_env"] == "prod"
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/views/test_trend.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `views/trend.py`**

```python
"""Build 6-month trend points from SQL results."""
from __future__ import annotations

from datetime import date, datetime

from ..filters import build_tag_filter, build_workspace_filter
from ..queries.loader import render_query
from ..sql_exec import SqlExecutor
from ..types import TrendPoint


def _format_month(val: object) -> str:
    if isinstance(val, (date, datetime)):
        return val.strftime("%b %Y")
    s = str(val)
    # Accept "2025-11-01" or "2025-11-01 00:00:00"
    return datetime.fromisoformat(s[:10]).strftime("%b %Y")


def build_trend_points(
    execu: SqlExecutor,
    *,
    price_table: str,
    start_date: str,
    end_date: str,
    workspace_ids: list[str] | None,
    tag_filters: dict[str, str] | None,
) -> list[TrendPoint]:
    ws_frag, ws_binds = build_workspace_filter(workspace_ids)
    tag_frag, tag_binds = build_tag_filter(tag_filters)
    sql = render_query(
        "trend_monthly",
        {
            "price_table": price_table,
            "workspace_filter": ws_frag,
            "tag_filter": tag_frag,
        },
    )
    raw = execu.query(
        sql,
        params={
            "start_date": start_date,
            "end_date": end_date,
            **ws_binds,
            **tag_binds,
        },
    )
    return [
        TrendPoint(
            month=_format_month(r["month"]),
            cost=float(r["monthly_cost"] or 0),
        )
        for r in raw
    ]
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/views/test_trend.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/views/trend.py tests/views/test_trend.py
git commit -m "$(cat <<'EOF'
Add trend view: build_trend_points

Co-authored-by: Isaac
EOF
)"
```

---

### Task 16: Audit view (dispatcher + cost-spikes check)

**Files:**
- Create: `databricks_finops_dashboard/views/audit.py`
- Create: `tests/views/test_audit.py`

- [ ] **Step 1: Write the test**

```python
from unittest.mock import MagicMock
from databricks_finops_dashboard.views.audit import run_checks, CHECKS

def test_cost_spikes_produces_findings():
    execu = MagicMock()
    execu.query.return_value = [
        {"workspace_id": "1", "product": "JOBS", "week": "2026-04-13",
         "weekly_cost": "1000.0", "prev_week": "700.0", "pct_change": "42.857"},
    ]
    findings = run_checks(
        execu, checks=["cost_spikes"],
        price_table="system.billing.list_prices",
        start_date="2026-02-17", end_date="2026-04-17",
        spike_threshold=25.0, idle_threshold=24.0,
    )
    assert len(findings) == 1
    f = findings[0]
    assert f["check"] == "cost_spikes"
    assert f["severity"] == "high"
    assert "42.9%" in f["detail"] or "42.86%" in f["detail"]

def test_unknown_check_raises():
    execu = MagicMock()
    import pytest
    with pytest.raises(KeyError):
        run_checks(execu, checks=["bogus"],
                   price_table="system.billing.list_prices",
                   start_date="x", end_date="y",
                   spike_threshold=25.0, idle_threshold=24.0)

def test_individual_check_failure_becomes_info_finding():
    execu = MagicMock()
    execu.query.side_effect = Exception("boom")
    findings = run_checks(
        execu, checks=["cost_spikes"],
        price_table="system.billing.list_prices",
        start_date="x", end_date="y",
        spike_threshold=25.0, idle_threshold=24.0,
    )
    assert len(findings) == 1
    assert findings[0]["severity"] == "info"
    assert "failed" in findings[0]["detail"].lower()

def test_registered_checks_cover_spec():
    assert set(CHECKS) == {
        "cost_spikes", "idle_warehouses", "zero_traffic_serving",
        "photon_eligible", "failed_jobs",
    }
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/views/test_audit.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `views/audit.py`**

```python
"""Audit-check registry + dispatcher. Failures in one check don't kill others."""
from __future__ import annotations

from collections.abc import Callable

from ..queries.loader import render_query
from ..sql_exec import SqlExecutor
from ..types import AuditFinding


def _check_cost_spikes(
    execu: SqlExecutor, *, price_table: str, start_date: str, end_date: str,
    spike_threshold: float, idle_threshold: float,
) -> list[AuditFinding]:
    del idle_threshold
    sql = render_query(
        "audit_cost_spikes",
        {
            "price_table": price_table,
            "workspace_filter": "",
            "tag_filter": "",
        },
    )
    raw = execu.query(
        sql, params={
            "threshold": spike_threshold, "start_date": start_date, "end_date": end_date,
        },
    )
    out: list[AuditFinding] = []
    for r in raw:
        pct = float(r["pct_change"])
        curr = float(r["weekly_cost"])
        prev = float(r["prev_week"])
        out.append(AuditFinding(
            check="cost_spikes",
            severity="high" if pct >= 1.5 * spike_threshold else "medium",
            subject=f"ws={r['workspace_id']} / {r['product']} / week={r['week']}",
            detail=f"+{pct:.1f}% week over week (${prev:,.2f} → ${curr:,.2f})",
            metrics={"pct_change": pct, "current": curr, "previous": prev},
        ))
    return out


# Stubs — filled in by Task 17
def _check_idle_warehouses(**_: object) -> list[AuditFinding]:
    raise NotImplementedError

def _check_zero_traffic_serving(**_: object) -> list[AuditFinding]:
    raise NotImplementedError

def _check_photon_eligible(**_: object) -> list[AuditFinding]:
    raise NotImplementedError

def _check_failed_jobs(**_: object) -> list[AuditFinding]:
    raise NotImplementedError


CHECKS: dict[str, Callable[..., list[AuditFinding]]] = {
    "cost_spikes": _check_cost_spikes,
    "idle_warehouses": _check_idle_warehouses,
    "zero_traffic_serving": _check_zero_traffic_serving,
    "photon_eligible": _check_photon_eligible,
    "failed_jobs": _check_failed_jobs,
}


def run_checks(
    execu: SqlExecutor,
    *,
    checks: list[str],
    price_table: str,
    start_date: str,
    end_date: str,
    spike_threshold: float,
    idle_threshold: float,
) -> list[AuditFinding]:
    findings: list[AuditFinding] = []
    for name in checks:
        fn = CHECKS[name]  # KeyError if unknown — caller responsibility
        try:
            findings.extend(
                fn(
                    execu=execu, price_table=price_table,
                    start_date=start_date, end_date=end_date,
                    spike_threshold=spike_threshold, idle_threshold=idle_threshold,
                )
            )
        except NotImplementedError:
            raise
        except Exception as e:
            findings.append(
                AuditFinding(
                    check=name, severity="info",
                    subject=name, detail=f"Check failed: {e}",
                    metrics={},
                )
            )
    return findings
```

MVP scope: the audit dispatcher does not thread workspace/tag filters into audit SQL templates; filters are applied at the cost/trend view layer only. Future work can expose `workspace_ids`/`tag_filters` on `run_checks` and pass-through to each check's `render_query` call + `params`.

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/views/test_audit.py -v`
Expected: PASS (the `NotImplementedError` paths aren't exercised because only `cost_spikes` is tested; the registry test doesn't invoke unimplemented checks).

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/views/audit.py tests/views/test_audit.py
git commit -m "$(cat <<'EOF'
Add audit dispatcher with cost-spikes check

Co-authored-by: Isaac
EOF
)"
```

---

### Task 17: Remaining audit checks

**Files:**
- Modify: `databricks_finops_dashboard/views/audit.py`
- Modify: `tests/views/test_audit.py`

- [ ] **Step 1: Write tests for each remaining check**

Mirror the `cost_spikes` test pattern: mock `execu.query.return_value` with shaped rows matching the corresponding SQL's SELECT list, call `run_checks(checks=[name], ...)`, assert the finding's shape.

> **Plan–SQL drift corrections (reconciled against Task 12 SQL):**
>
> - **idle_warehouses** (`audit_idle_warehouses.sql` SELECT list: `workspace_id, warehouse_id, warehouse_name, warehouse_type, warehouse_size, query_count, query_span_hours`)
>   - `uptime_hours` was renamed to `query_span_hours` (it's MIN→MAX query span, not true uptime).
>   - `wasted_cost` column does not exist — drop from test rows and metrics.
> - **zero_traffic_serving** (`audit_zero_traffic_serving.sql` SELECT list: `workspace_id, endpoint_id, endpoint_name, served_entity_id, served_entity_name, entity_type, request_count, last_request_time`)
>   - `days_since_last_request` column does not exist; use `request_count` (always 0) + `last_request_time` (TIMESTAMP or NULL).
>   - Detail: `f"0 requests; last seen {last_request_time or 'never'}"`.
> - **photon_eligible** (`audit_photon_eligible.sql` SELECT list: `workspace_id, product, sku_name, dbus, cost`)
>   - Query is NOT keyed by job; it's keyed by `(workspace_id, product, sku_name)`.
>   - Replace `{job_id, job_name, dbu_non_photon}` with `{workspace_id, product, sku_name, dbus, cost}`.
>   - Subject: `f"ws={workspace_id} / {product} / {sku_name}"`; metrics: `{"dbus": dbus, "cost": cost}`.
> - **failed_jobs** (`audit_failed_jobs.sql` SELECT list: `workspace_id, job_id, job_name, run_id, termination_code, run_start, run_end, run_cost`)
>   - Query returns run-level rows, not per-job aggregates. `failure_count` and `wasted_dbu` do not exist.
>   - Replace `{job_id, job_name, failure_count, wasted_dbu}` with `{workspace_id, job_id, job_name, run_id, termination_code, run_start, run_end, run_cost}`.
>   - Subject: `f"ws={workspace_id} / {job_name or job_id} / run={run_id}"`; metrics: `{"run_cost": float(run_cost)}`; detail mentions `termination_code` + `run_cost`.

- **idle_warehouses**: input row `{workspace_id, warehouse_id, warehouse_name, warehouse_type, warehouse_size, query_count, query_span_hours}`; severity = `medium`; detail mentions `query_span_hours` + `query_count`.
- **zero_traffic_serving**: input row `{workspace_id, endpoint_id, endpoint_name, served_entity_id, served_entity_name, entity_type, request_count, last_request_time}`; severity = `info`; detail = `"0 requests; last seen <time or 'never'>"`.
- **photon_eligible**: input row `{workspace_id, product, sku_name, dbus, cost}`; severity = `medium`; detail mentions DBUs and cost.
- **failed_jobs**: input row `{workspace_id, job_id, job_name, run_id, termination_code, run_start, run_end, run_cost}`; severity = `medium`; detail mentions `termination_code` + `run_cost`.

- [ ] **Step 2: Run tests — fail**

Run: `uv run pytest tests/views/test_audit.py -v`
Expected: FAIL (`NotImplementedError`).

- [ ] **Step 3: Implement each check**

Replace the `_check_*` stubs in `audit.py`. Each follows the same pattern: render the SQL, run with binds, map rows to `AuditFinding` dicts. Keep bodies small — if a check needs more than ~15 lines, it probably belongs in its own module (but for v1 the dispatcher file is fine).

- [ ] **Step 4: Run tests — pass**

Run: `uv run pytest tests/views/test_audit.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/views/audit.py tests/views/test_audit.py
git commit -m "$(cat <<'EOF'
Implement idle-warehouses, zero-traffic-serving, photon, failed-jobs audit checks

Co-authored-by: Isaac
EOF
)"
```

---

## Phase 4 — Rendering and export

### Task 18: Formatting helpers

**Files:**
- Create: `databricks_finops_dashboard/render/__init__.py`
- Create: `databricks_finops_dashboard/render/formatting.py`
- Create: `tests/render/test_formatting.py`

- [ ] **Step 1: Write the test**

```python
from databricks_finops_dashboard.render.formatting import fmt_money, fmt_delta

def test_fmt_money_zero():
    assert fmt_money(0) == "$0.00"

def test_fmt_money_thousand_separator():
    assert fmt_money(1234567.89) == "$1,234,567.89"

def test_fmt_delta_positive():
    assert fmt_delta(25.5) == "⬆ 25.50%"

def test_fmt_delta_negative():
    assert fmt_delta(-10.0) == "⬇ 10.00%"

def test_fmt_delta_zero():
    assert fmt_delta(0.0) == "➡ 0.00%"

def test_fmt_delta_none():
    assert fmt_delta(None) == "—"
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/render/test_formatting.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `render/formatting.py`**

```python
"""Display helpers. Pure functions — no I/O, no Rich markup."""
from __future__ import annotations


def fmt_money(v: float) -> str:
    return f"${v:,.2f}"


def fmt_delta(pct: float | None) -> str:
    if pct is None:
        return "—"
    if pct > 0:
        return f"⬆ {pct:.2f}%"
    if pct < 0:
        return f"⬇ {abs(pct):.2f}%"
    return "➡ 0.00%"
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/render/test_formatting.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/render/ tests/render/
git commit -m "$(cat <<'EOF'
Add money/delta formatters

Co-authored-by: Isaac
EOF
)"
```

---

### Task 19: Rich tables for cost/budget/audit

**Files:**
- Create: `databricks_finops_dashboard/render/tables.py`
- Create: `tests/render/test_tables.py`

- [ ] **Step 1: Write the test**

```python
from rich.console import Console
from io import StringIO
from databricks_finops_dashboard.render.tables import (
    cost_table, budget_table, audit_table,
)

def _render(table):
    buf = StringIO()
    Console(file=buf, force_terminal=False, width=200).print(table)
    return buf.getvalue()

def test_cost_table_includes_rows():
    rows = [{
        "dimensions": {"workspace_id": "1", "product": "JOBS"},
        "display_name": "prod",
        "current_cost": 100.0, "previous_cost": 80.0, "pct_change": 25.0,
    }]
    out = _render(cost_table(rows))
    assert "prod" in out
    assert "JOBS" in out
    assert "$100.00" in out
    assert "25.00%" in out

def test_cost_table_single_dim_grouping():
    rows = [{
        "dimensions": {"sku_name": "STANDARD_DBU"},
        "display_name": None,
        "current_cost": 10.0, "previous_cost": 5.0, "pct_change": 100.0,
    }]
    out = _render(cost_table(rows))
    assert "STANDARD_DBU" in out
    assert "100.00%" in out

def test_budget_table_shows_policy_cost():
    # DRIFT (Task 19): BudgetRow was narrowed to {policy_id, period_cost} in Task 11
    # because system.billing.budget_policy is not a documented system table; name/amount/pct
    # resolution is deferred to a future task calling the Budget Policy REST API.
    rows = [{"policy_id": "p1", "period_cost": 1100.0}]
    out = _render(budget_table(rows))
    assert "p1" in out
    assert "$1,100.00" in out

def test_audit_table_empty_state():
    out = _render(audit_table([]))
    assert "No findings" in out
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/render/test_tables.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `render/tables.py`**

```python
"""Rich Table builders. Pure — returns Table, doesn't print."""
from __future__ import annotations

from rich.table import Table

from ..types import AuditFinding, BudgetRow, CostRow
from .formatting import fmt_delta, fmt_money


_DIM_LABEL = {
    "workspace_id": "Workspace",
    "product": "Product",
    "sku_name": "SKU",
    "tag_value": "Tag value",
}


def cost_table(rows: list[CostRow]) -> Table:
    # Column set follows the first row's dimensions; rows should be homogeneous
    # since one SQL query produced them.
    dim_keys: list[str] = list(rows[0]["dimensions"].keys()) if rows else ["workspace_id"]
    t = Table(title="Cost", show_lines=True)
    for k in dim_keys:
        t.add_column(_DIM_LABEL.get(k, k))
    t.add_column("Previous", justify="right")
    t.add_column("Current", justify="right")
    t.add_column("Δ")
    for r in rows:
        cells = []
        for k in dim_keys:
            val = r["dimensions"].get(k, "")
            if k == "workspace_id" and r.get("display_name"):
                val = r["display_name"]
            cells.append(val)
        cells += [
            fmt_money(r["previous_cost"]),
            fmt_money(r["current_cost"]),
            fmt_delta(r.get("pct_change")),
        ]
        t.add_row(*cells)
    return t


def budget_table(rows: list[BudgetRow]) -> Table:
    # NOTE: BudgetRow is narrowed to {policy_id, period_cost} because
    # system.billing.budget_policy is not a documented system table; name/amount/pct
    # resolution is deferred to a future task that calls the Budget Policy REST API.
    t = Table(title="Budget status", show_lines=True)
    t.add_column("Policy")
    t.add_column("Period cost", justify="right")
    for r in rows:
        t.add_row(r["policy_id"], fmt_money(r["period_cost"]))
    return t


def audit_table(findings: list[AuditFinding]) -> Table:
    t = Table(title="Audit findings", show_lines=True)
    t.add_column("Check")
    t.add_column("Severity")
    t.add_column("Subject")
    t.add_column("Detail")
    if not findings:
        t.add_row("—", "—", "—", "No findings")
        return t
    for f in findings:
        t.add_row(f["check"], f["severity"], f["subject"], f["detail"])
    return t
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/render/test_tables.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/render/tables.py tests/render/test_tables.py
git commit -m "$(cat <<'EOF'
Add Rich tables for cost, budget, audit views

Co-authored-by: Isaac
EOF
)"
```

---

### Task 20: Rich bar chart for trend

**Files:**
- Create: `databricks_finops_dashboard/render/bars.py`
- Create: `tests/render/test_bars.py`

- [ ] **Step 1: Write the test**

```python
from io import StringIO
from rich.console import Console
from databricks_finops_dashboard.render.bars import trend_bars

def test_bars_include_each_month_and_scaled_bar():
    pts = [
        {"month": "Jan 2026", "cost": 100.0},
        {"month": "Feb 2026", "cost": 200.0},
    ]
    buf = StringIO()
    Console(file=buf, force_terminal=False, width=80).print(trend_bars(pts))
    out = buf.getvalue()
    assert "Jan 2026" in out
    assert "Feb 2026" in out
    assert "$100.00" in out
    assert "$200.00" in out

def test_empty_is_safe():
    buf = StringIO()
    Console(file=buf, force_terminal=False, width=80).print(trend_bars([]))
    assert "No data" in buf.getvalue()
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/render/test_bars.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `render/bars.py`**

```python
"""Simple horizontal bar chart using Rich text."""
from __future__ import annotations

from rich.console import Group
from rich.panel import Panel
from rich.text import Text

from ..types import TrendPoint
from .formatting import fmt_money

_BAR_WIDTH = 40


def trend_bars(points: list[TrendPoint]) -> Panel:
    if not points:
        return Panel(Text("No data"), title="6-month trend")
    max_cost = max((p["cost"] for p in points), default=0.0) or 1.0
    lines: list[Text] = []
    for p in points:
        frac = p["cost"] / max_cost
        bar = "█" * int(round(frac * _BAR_WIDTH))
        lines.append(
            Text.assemble(
                (f"{p['month']:>10}  ", "bold"),
                (bar, "cyan"),
                (f"  {fmt_money(p['cost'])}", "dim"),
            )
        )
    return Panel(Group(*lines), title="6-month trend")
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/render/test_bars.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/render/bars.py tests/render/test_bars.py
git commit -m "$(cat <<'EOF'
Add trend bar chart

Co-authored-by: Isaac
EOF
)"
```

---

### Task 21: Export — CSV and JSON

**Files:**
- Create: `databricks_finops_dashboard/export/__init__.py`
- Create: `databricks_finops_dashboard/export/csv.py`
- Create: `databricks_finops_dashboard/export/json.py`
- Create: `tests/export/test_csv.py`
- Create: `tests/export/test_json.py`

- [ ] **Step 1: Write CSV test**

```python
from databricks_finops_dashboard.export.csv import cost_to_csv

def test_cost_csv_has_header_and_rows():
    rows = [
        {
            "dimensions": {"workspace_id": "1", "product": "JOBS"},
            "display_name": "prod",
            "current_cost": 100.0, "previous_cost": 80.0, "pct_change": 25.0,
        },
    ]
    blob = cost_to_csv(rows)
    text = blob.decode("utf-8")
    # Header is the union of dimension keys (deterministic order), then metrics.
    assert text.startswith("workspace_id,product,display_name,current_cost,previous_cost,pct_change")
    assert "1,JOBS,prod" in text

def test_cost_csv_single_dim_grouping():
    rows = [
        {"dimensions": {"sku_name": "STANDARD"}, "display_name": None,
         "current_cost": 1.0, "previous_cost": 1.0, "pct_change": 0.0},
    ]
    text = cost_to_csv(rows).decode("utf-8")
    assert text.startswith("sku_name,display_name,current_cost,previous_cost,pct_change")
```

- [ ] **Step 2: Write JSON test**

```python
import json
from databricks_finops_dashboard.export.json import dashboard_to_json

def test_dashboard_json_contains_sections():
    blob = dashboard_to_json(
        run_meta={"profile": "p", "pricing_source": "list", "account_id": "a",
                  "window": {"curr_start": "x", "curr_end": "y"}},
        cost_rows=[], budget_rows=[], trend_points=[], audit_findings=[],
    )
    data = json.loads(blob)
    assert data["run"]["profile"] == "p"
    assert "cost" in data and "budget" in data and "trend" in data and "audit" in data
```

- [ ] **Step 3: Run tests — fail**

Run: `uv run pytest tests/export/ -v`
Expected: FAIL.

- [ ] **Step 4: Implement CSV**

```python
"""CSV writers. One function per row shape; returns bytes."""
from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping  # DRIFT: UP rule — use collections.abc not typing
from typing import Any


def _write(rows: Iterable[Mapping[str, object]], fields: list[str]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue().encode("utf-8")


def cost_to_csv(rows: list[dict[str, Any]]) -> bytes:  # DRIFT: list[dict[str, Any]] for strict mypy
    if not rows:
        return _write(
            [],
            ["workspace_id", "display_name", "current_cost", "previous_cost", "pct_change"],
        )  # DRIFT: split across lines to stay under 100-char line limit (E501)
    dim_keys = list(rows[0]["dimensions"].keys())
    fields = [*dim_keys, "display_name", "current_cost", "previous_cost", "pct_change"]
    flat = [
        {
            **r["dimensions"],
            "display_name": r.get("display_name"),
            "current_cost": r["current_cost"],
            "previous_cost": r["previous_cost"],
            "pct_change": r["pct_change"],
        }
        for r in rows
    ]
    return _write(flat, fields)


# DRIFT: BudgetRow narrowed to {policy_id, period_cost} — system.billing.budget_policy
# is not a documented system table; policy name/budget-amount/pct-used resolution
# deferred pending Budget Policy REST API.
def budget_to_csv(rows: list[dict[str, Any]]) -> bytes:  # DRIFT: list[dict[str, Any]]
    return _write(rows, ["policy_id", "period_cost"])


def trend_to_csv(points: list[dict[str, Any]]) -> bytes:  # DRIFT: list[dict[str, Any]]
    return _write(points, ["month", "cost"])


def audit_to_csv(findings: list[dict[str, Any]]) -> bytes:  # DRIFT: list[dict[str, Any]]
    rows = [
        {**f, "metrics": ",".join(f"{k}={v}" for k, v in f.get("metrics", {}).items())}
        for f in findings
    ]
    return _write(rows, ["check", "severity", "subject", "detail", "metrics"])
```

- [ ] **Step 5: Implement JSON**

```python
"""Single-JSON dashboard dump."""
from __future__ import annotations

import json
from typing import Any


def dashboard_to_json(
    *,
    run_meta: dict[str, Any],
    cost_rows: list[dict[str, Any]],  # DRIFT: parameterized for strict mypy
    budget_rows: list[dict[str, Any]],  # DRIFT: parameterized for strict mypy
    trend_points: list[dict[str, Any]],  # DRIFT: parameterized for strict mypy
    audit_findings: list[dict[str, Any]],  # DRIFT: parameterized for strict mypy
) -> bytes:
    payload = {
        "run": run_meta,
        "cost": cost_rows,
        "budget": budget_rows,
        "trend": trend_points,
        "audit": audit_findings,
    }
    return json.dumps(payload, indent=2, default=str).encode("utf-8")
```

- [ ] **Step 6: Run tests — pass**

Run: `uv run pytest tests/export/ -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add databricks_finops_dashboard/export/ tests/export/
git commit -m "$(cat <<'EOF'
Add CSV and JSON exporters

Co-authored-by: Isaac
EOF
)"
```

---

### Task 22: Export — PDF

**Files:**
- Create: `databricks_finops_dashboard/export/pdf.py`
- Create: `tests/export/test_pdf.py`

- [ ] **Step 1: Write the test**

```python
from databricks_finops_dashboard.export.pdf import dashboard_to_pdf

def test_pdf_bytes_have_header_and_are_valid():
    blob = dashboard_to_pdf(
        title="Test Run",
        run_meta={"profile": "p", "pricing_source": "list",
                  "window": "2026-03-19 → 2026-04-17"},
        cost_rows=[{
            "dimensions": {"workspace_id": "1", "product": "JOBS"},
            "display_name": "prod",
            "current_cost": 100.0, "previous_cost": 80.0, "pct_change": 25.0,
        }],
        budget_rows=[],
        trend_points=[{"month": "Mar 2026", "cost": 100.0}],
        audit_findings=[],
    )
    assert blob.startswith(b"%PDF-")
    assert len(blob) > 1000
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/export/test_pdf.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `export/pdf.py`**

```python
"""PDF export using reportlab. Simple: title + metadata + tables + trend bars."""
from __future__ import annotations

import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _rows_to_table(header: list[str], rows: list[list[Any]]) -> Table:
    data = [header, *rows]
    t = Table(data, repeatRows=1)
    t.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
        ])
    )
    return t


# DRIFT: list[dict] → list[dict[str, Any]] (mypy strict); nested _cost_row hoisted
# to module level and takes dim_keys as an explicit parameter; BudgetRow narrowed to
# {policy_id, period_cost} — policy name / budget-amount / pct-used deferred pending
# Budget Policy REST API.
def _cost_row(r: dict[str, Any], dim_keys: list[str]) -> list[Any]:
    cells: list[Any] = []
    for k in dim_keys:
        v = r["dimensions"].get(k, "")
        if k == "workspace_id" and r.get("display_name"):
            v = r["display_name"]
        cells.append(v)
    cells += [
        f"${r['previous_cost']:,.2f}",
        f"${r['current_cost']:,.2f}",
        f"{r['pct_change']:.2f}%" if r.get("pct_change") is not None else "—",
    ]
    return cells


def dashboard_to_pdf(
    *,
    title: str,
    run_meta: dict[str, Any],
    cost_rows: list[dict[str, Any]],
    budget_rows: list[dict[str, Any]],
    trend_points: list[dict[str, Any]],
    audit_findings: list[dict[str, Any]],
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=title)
    styles = getSampleStyleSheet()
    story: list[Any] = [Paragraph(title, styles["Title"]), Spacer(1, 12)]
    meta_lines = "<br/>".join(f"<b>{k}:</b> {v}" for k, v in run_meta.items())
    story += [Paragraph(meta_lines, styles["Normal"]), Spacer(1, 12)]

    if cost_rows:
        story += [Paragraph("Cost", styles["Heading2"])]
        dim_keys = list(cost_rows[0]["dimensions"].keys())
        header = [k.replace("_", " ").title() for k in dim_keys] + ["Previous", "Current", "Δ %"]
        story += [_rows_to_table(header, [_cost_row(r, dim_keys) for r in cost_rows]), Spacer(1, 12)]

    if budget_rows:
        story += [Paragraph("Budget", styles["Heading2"])]
        story += [_rows_to_table(
            ["Policy", "Period cost"],
            [[r["policy_id"], f"${r['period_cost']:,.2f}"] for r in budget_rows],
        ), Spacer(1, 12)]

    if trend_points:
        story += [Paragraph("6-month trend", styles["Heading2"])]
        story += [_rows_to_table(
            ["Month", "Cost"],
            [[p["month"], f"${p['cost']:,.2f}"] for p in trend_points],
        ), Spacer(1, 12)]

    if audit_findings:
        story += [Paragraph("Audit findings", styles["Heading2"])]
        story += [_rows_to_table(
            ["Check", "Severity", "Subject", "Detail"],
            [[f["check"], f["severity"], f["subject"], f["detail"]] for f in audit_findings],
        )]

    doc.build(story)
    return buf.getvalue()
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/export/test_pdf.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/export/pdf.py tests/export/test_pdf.py
git commit -m "$(cat <<'EOF'
Add PDF exporter (reportlab)

Co-authored-by: Isaac
EOF
)"
```

---

## Phase 5 — Transport

### Task 23: Transport interface + local

**Files:**
- Create: `databricks_finops_dashboard/transport/__init__.py`
- Create: `databricks_finops_dashboard/transport/local.py`
- Create: `tests/transport/test_local.py`

- [ ] **Step 1: Write the test**

```python
from pathlib import Path
from databricks_finops_dashboard.transport.local import LocalTransport

def test_writes_file(tmp_path):
    t = LocalTransport(str(tmp_path))
    t.put("report.csv", b"hello")
    assert (tmp_path / "report.csv").read_bytes() == b"hello"

def test_creates_parent_dirs(tmp_path):
    t = LocalTransport(str(tmp_path / "nested"))
    t.put("a.json", b"{}")
    assert (tmp_path / "nested" / "a.json").read_bytes() == b"{}"
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/transport/test_local.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement transport interface + local**

`databricks_finops_dashboard/transport/__init__.py`:

```python
"""Transport: where exported files go."""
from __future__ import annotations

from typing import Protocol


class Transport(Protocol):
    def put(self, filename: str, blob: bytes) -> None: ...
```

`databricks_finops_dashboard/transport/local.py`:

```python
"""Write files to a local directory."""
from __future__ import annotations

from pathlib import Path


class LocalTransport:
    def __init__(self, directory: str) -> None:
        self._dir = Path(directory)

    def put(self, filename: str, blob: bytes) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        (self._dir / filename).write_bytes(blob)
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/transport/test_local.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/transport/ tests/transport/
git commit -m "$(cat <<'EOF'
Add Transport protocol + local transport

Co-authored-by: Isaac
EOF
)"
```

---

### Task 24: UC Volume transport

**Files:**
- Create: `databricks_finops_dashboard/transport/volume.py`
- Create: `tests/transport/test_volume.py`

- [ ] **Step 1: Write the test**

```python
from unittest.mock import MagicMock
import pytest
from databricks_finops_dashboard.transport.volume import VolumeTransport, VolumeError

def test_put_calls_files_upload():
    client = MagicMock()
    t = VolumeTransport(client, "main.finops.reports/monthly")
    t.put("a.csv", b"hello")
    client.files.upload.assert_called_once()
    kwargs = client.files.upload.call_args.kwargs
    assert kwargs["file_path"].endswith("/Volumes/main/finops/reports/monthly/a.csv")
    # contents passed through as stream
    assert kwargs["overwrite"] is True

def test_rejects_bad_path():
    client = MagicMock()
    with pytest.raises(VolumeError):
        VolumeTransport(client, "not-a-volume-path")
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/transport/test_volume.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `transport/volume.py`**

```python
"""Upload files to a Unity Catalog Volume via the Databricks Files API."""
from __future__ import annotations

import io
import re
from typing import Any


class VolumeError(RuntimeError):
    pass


_PATH_RE = re.compile(r"^(?P<cat>[^.]+)\.(?P<sch>[^.]+)\.(?P<vol>[^/]+)(?:/(?P<prefix>.+))?$")


class VolumeTransport:
    def __init__(self, client: Any, volume_path: str) -> None:
        m = _PATH_RE.match(volume_path)
        if not m:
            raise VolumeError(f"Expected catalog.schema.volume[/prefix], got {volume_path!r}")
        self._client = client
        self._base = f"/Volumes/{m['cat']}/{m['sch']}/{m['vol']}"
        if m["prefix"]:
            self._base += "/" + m["prefix"].rstrip("/")

    def put(self, filename: str, blob: bytes) -> None:
        path = f"{self._base}/{filename}"
        self._client.files.upload(file_path=path, contents=io.BytesIO(blob), overwrite=True)
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/transport/test_volume.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/transport/volume.py tests/transport/test_volume.py
git commit -m "$(cat <<'EOF'
Add UC Volume transport via Files API

Co-authored-by: Isaac
EOF
)"
```

---

### Task 25: Slack transport

**Files:**
- Create: `databricks_finops_dashboard/transport/slack.py`
- Create: `tests/transport/test_slack.py`

- [ ] **Step 1: Write the test**

```python
from unittest.mock import MagicMock
from databricks_finops_dashboard.transport.slack import SlackTransport

def test_uploads_file_to_channel():
    webclient = MagicMock()
    t = SlackTransport(webclient, channel="C123", message="run complete")
    t.put("r.pdf", b"%PDF-")
    webclient.files_upload_v2.assert_called_once()
    kwargs = webclient.files_upload_v2.call_args.kwargs
    assert kwargs["channel"] == "C123"
    assert kwargs["filename"] == "r.pdf"
    assert kwargs["initial_comment"] == "run complete"
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/transport/test_slack.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `transport/slack.py`**

```python
"""Push files to a Slack channel. Token provided via WebClient passed in."""
from __future__ import annotations

from typing import Any


class SlackTransport:
    def __init__(self, client: Any, channel: str, message: str = "") -> None:
        self._client = client
        self._channel = channel
        self._message = message

    def put(self, filename: str, blob: bytes) -> None:
        self._client.files_upload_v2(
            channel=self._channel,
            filename=filename,
            content=blob,
            initial_comment=self._message or None,
        )
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/transport/test_slack.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/transport/slack.py tests/transport/test_slack.py
git commit -m "$(cat <<'EOF'
Add Slack transport (files_upload_v2)

Co-authored-by: Isaac
EOF
)"
```

---

## Phase 6 — CLI

### Task 26: CLI parser

**Files:**
- Create: `databricks_finops_dashboard/cli.py`
- Create: `tests/test_cli_parser.py`

- [ ] **Step 1: Write the test**

```python
from databricks_finops_dashboard.cli import build_parser

def test_cost_subcommand():
    p = build_parser()
    args = p.parse_args(["cost", "-p", "prod", "-t", "30"])
    assert args.subcommand == "cost"
    assert args.profile == "prod"
    assert args.time_range == 30

def test_last_month_time_range():
    p = build_parser()
    args = p.parse_args(["cost", "-t", "last-month"])
    assert args.time_range == "last-month"

def test_audit_checks_multi():
    p = build_parser()
    args = p.parse_args(["audit", "--checks", "cost_spikes", "failed_jobs"])
    assert args.subcommand == "audit"
    assert args.checks == ["cost_spikes", "failed_jobs"]

def test_configure_subcommand():
    p = build_parser()
    args = p.parse_args(["configure"])
    assert args.subcommand == "configure"

def test_report_type_validation():
    p = build_parser()
    import pytest
    with pytest.raises(SystemExit):
        p.parse_args(["cost", "-y", "docx"])

def test_tag_filters_parsed_as_dict():
    p = build_parser()
    args = p.parse_args(["cost", "--tag", "team=data", "env=prod"])
    assert args.tag == {"team": "data", "env": "prod"}

def test_tag_filter_without_equals_rejected():
    p = build_parser()
    import pytest
    with pytest.raises(SystemExit):
        p.parse_args(["cost", "--tag", "no-equals-sign"])

def test_group_by_accepts_static_and_tag_forms():
    p = build_parser()
    for v in ("workspace", "product", "sku", "tag:team"):
        args = p.parse_args(["cost", "--group-by", v])
        assert args.group_by == v

def test_group_by_rejects_unknown():
    p = build_parser()
    import pytest
    with pytest.raises(SystemExit):
        p.parse_args(["cost", "--group-by", "workspaces"])  # typo
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_cli_parser.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement parser**

Build with argparse and subparsers. Factor into a `build_parser()` function for testability. Don't wire up execution yet.

```python
"""CLI parser. Keep execution wiring in main()."""
from __future__ import annotations

import argparse
import re

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_STATIC_GROUP_BY = {"workspace", "product", "sku"}


def _parse_time_range(v: str) -> int | str:
    if v.lower() == "last-month":
        return "last-month"
    try:
        return int(v)
    except ValueError as e:
        raise argparse.ArgumentTypeError(
            "time-range must be int days or 'last-month'"
        ) from e


def _parse_group_by(v: str) -> str:
    if v in _STATIC_GROUP_BY:
        return v
    if v.startswith("tag:"):
        key = v[len("tag:"):]
        if _IDENT_RE.match(key):
            return v
    raise argparse.ArgumentTypeError(
        f"group-by must be one of {sorted(_STATIC_GROUP_BY)} or 'tag:<identifier>'"
    )


class _TagKVAction(argparse.Action):
    """Collect --tag key=value pairs into a dict; reject entries without '='."""

    def __call__(self, parser, namespace, values, option_string=None):
        out: dict[str, str] = getattr(namespace, self.dest, None) or {}
        for item in values:
            if "=" not in item:
                raise argparse.ArgumentTypeError(
                    f"--tag expects key=value pairs; got {item!r}"
                )
            k, _, val = item.partition("=")
            if not _IDENT_RE.match(k):
                raise argparse.ArgumentTypeError(
                    f"--tag key {k!r} must be a bare identifier"
                )
            out[k] = val
        setattr(namespace, self.dest, out)


def _add_shared(p: argparse.ArgumentParser) -> None:
    p.add_argument("-p", "--profile", default=None)
    p.add_argument("--warehouse-id", default=None)
    p.add_argument("--pricing", choices=["auto", "account", "list"], default="auto")
    p.add_argument("-c", "--config-file", default=None)
    p.add_argument("-w", "--workspaces", nargs="+", default=None)
    p.add_argument("-t", "--time-range", type=_parse_time_range, default=None)
    p.add_argument("-g", "--tag", nargs="+", action=_TagKVAction, default=None)
    p.add_argument("-n", "--report-name", default=None)
    p.add_argument(
        "-y", "--report-type", nargs="+",
        choices=["csv", "json", "pdf"], default=[],
    )
    p.add_argument("-d", "--dir", default=None)
    p.add_argument("--volume", default=None)
    p.add_argument("--slack", default=None)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="databricks-finops")
    sub = p.add_subparsers(dest="subcommand", required=True)

    p_cost = sub.add_parser("cost")
    _add_shared(p_cost)
    p_cost.add_argument("--group-by", type=_parse_group_by, default=None)

    p_trend = sub.add_parser("trend")
    _add_shared(p_trend)
    p_trend.add_argument("--group-by", type=_parse_group_by, default=None)

    p_audit = sub.add_parser("audit")
    _add_shared(p_audit)
    p_audit.add_argument("--checks", nargs="+", default=None)
    p_audit.add_argument("--spike-threshold", type=float, default=25.0)
    p_audit.add_argument("--idle-threshold", type=float, default=24.0)

    p_cfg = sub.add_parser("configure")
    _add_shared(p_cfg)

    return p


def main(argv: list[str] | None = None) -> int:
    """Entry point; delegated wiring added in a later task."""
    from .runner import run
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args)
```

- [ ] **Step 4: Run test — pass**

Run: `uv run pytest tests/test_cli_parser.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add databricks_finops_dashboard/cli.py tests/test_cli_parser.py
git commit -m "$(cat <<'EOF'
Add CLI parser with cost/trend/audit/configure subcommands

Co-authored-by: Isaac
EOF
)"
```

---

### Task 27: Runner — wire views → render → export → transport

**Files:**
- Create: `databricks_finops_dashboard/runner.py`
- Create: `tests/test_runner.py`

- [ ] **Step 1: Write the test**

Focus tests on orchestration: given a parsed `args`, the runner should call the right view, build the expected exports, and pick the right transport. Mock everything else. Example:

```python
import argparse
import pytest
from unittest.mock import MagicMock, patch
from databricks_finops_dashboard.runner import run

def _args(**kw):
    ns = argparse.Namespace(
        subcommand="cost", profile=None, warehouse_id="wh1", pricing="auto",
        config_file=None, workspaces=None, time_range=30, tag=None,
        report_name=None, report_type=[], dir=None, volume=None, slack=None,
        group_by="workspace",
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns

@patch("databricks_finops_dashboard.runner.build_client")
@patch("databricks_finops_dashboard.runner.validate_warehouse")
@patch("databricks_finops_dashboard.runner.resolve_pricing_source", return_value=("list", "system.billing.list_prices"))
@patch("databricks_finops_dashboard.runner.build_cost_rows", return_value=[])
@patch("databricks_finops_dashboard.runner.build_budget_rows", return_value=[])
def test_cost_run_prints_and_exits_zero(bbr, bcr, rps, vw, bc, capsys):
    bc.return_value = MagicMock()
    rc = run(_args())
    assert rc == 0
    out = capsys.readouterr().out
    assert "Cost by workspace" in out or "Cost" in out

@patch("databricks_finops_dashboard.runner.build_client")
@patch("databricks_finops_dashboard.runner.validate_warehouse")
@patch("databricks_finops_dashboard.runner.resolve_pricing_source", return_value=("list", "system.billing.list_prices"))
@patch("databricks_finops_dashboard.runner.build_cost_rows", return_value=[])
@patch("databricks_finops_dashboard.runner.build_budget_rows", return_value=[])
def test_csv_export_uses_local_transport_when_dir_set(bbr, bcr, rps, vw, bc, tmp_path):
    bc.return_value = MagicMock()
    args = _args(report_name="r", report_type=["csv"], dir=str(tmp_path))
    rc = run(args)
    assert rc == 0
    assert (tmp_path / "r_cost.csv").exists()

def test_slack_requires_bot_token_env(monkeypatch):
    """--slack without SLACK_BOT_TOKEN must fail BEFORE any client build / query."""
    monkeypatch.delenv("SLACK_BOT_TOKEN", raising=False)
    with patch("databricks_finops_dashboard.runner.build_client") as bc:
        with pytest.raises(SystemExit, match="SLACK_BOT_TOKEN"):
            run(_args(slack="#finops", report_name="r", report_type=["csv"]))
        bc.assert_not_called()

@patch("databricks_finops_dashboard.runner.build_client")
@patch("databricks_finops_dashboard.runner.validate_warehouse")
@patch("databricks_finops_dashboard.runner.resolve_pricing_source", return_value=("list", "system.billing.list_prices"))
@patch("databricks_finops_dashboard.runner.build_cost_rows", return_value=[])
@patch("databricks_finops_dashboard.runner.build_budget_rows", return_value=[])
def test_cost_run_passes_group_by_and_tag_filters(bbr, bcr, rps, vw, bc):
    """Runner must thread --group-by and --tag filters through to the view."""
    bc.return_value = MagicMock()
    rc = run(_args(group_by="tag:team", tag={"env": "prod"}))
    assert rc == 0
    kwargs = bcr.call_args.kwargs
    assert kwargs["group_by"] == "tag:team"
    assert kwargs["tag_filters"] == {"env": "prod"}
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_runner.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `runner.py`**

Single `run(args)` function. Responsibilities, in order:

1. **Fail-fast arg validation** (before any client build or query):
   - If `args.slack` is set and `SLACK_BOT_TOKEN` env var is empty/missing, raise `SystemExit("--slack requires SLACK_BOT_TOKEN env var")`.
   - If `args.report_type` is set and `args.report_name` is not, raise `SystemExit("--report-type requires --report-name")`.
2. Load config file (if any), merge with argparse namespace, materialize a `Config` dict.
3. Build `WorkspaceClient` via `auth.build_client`.
4. If no warehouse_id after merge, kick off interactive picker (fail fast if non-TTY).
5. Validate warehouse (`warehouse.validate_warehouse`).
6. Build `SqlExecutor`.
7. Resolve pricing source.
8. Derive windows (`windows.derive_windows`).
9. Resolve filter inputs once, reused across views:
   - `tag_filters: dict[str, str] = args.tag or {}` (parser already returns a dict).
   - `workspace_ids: list[str] | None`:
     - If `args.workspaces` is None, leave as `None` (no filter).
     - Else, load `sql/workspaces_lookup.sql` and call `ex.fetchall(sql, {})` to pull all `(workspace_id, workspace_name)` rows, then map each name or id in `args.workspaces` to an ID. Any name that doesn't match a known workspace → raise `SystemExit(f"unknown workspace: {name}")`.
10. Dispatch by `args.subcommand`:
    - `cost` → `build_cost_rows(ex, price_table=..., curr/prev/start/end=..., group_by=args.group_by, workspace_ids=workspace_ids, tag_filters=tag_filters)` + `build_budget_rows(ex, price_table=..., start_date=..., end_date=..., workspace_ids=workspace_ids, tag_filters=tag_filters)` → render + export. **DRIFT FIXED:** `build_budget_rows` requires all 5 keyword args (`price_table`, `start_date`, `end_date`, `workspace_ids`, `tag_filters`).
    - `trend` → `build_trend_points(ex, start_date=..., end_date=..., workspace_ids=workspace_ids, tag_filters=tag_filters)` → render + export.
    - `audit` → `run_checks(ex, checks=args.checks or list(CHECKS.keys()), price_table=..., start_date=..., end_date=..., spike_threshold=..., idle_threshold=...)` → render + export. **DRIFT FIXED:** `run_checks` takes `price_table`, `start_date`, `end_date`, `spike_threshold`, `idle_threshold` — not a `thresholds` dict. (Audit checks operate on system.compute / system.lakeflow / system.query, not `system.billing.usage`, so `--workspaces` / `--tag` filters are not threaded in and the argparse values are unused when `subcommand == "audit"`.)
    - `configure` → run picker + persist warehouse_id to config path; done.
11. If `--report-type`/`--report-name` set, produce CSV/JSON/PDF bytes and send through transport:
    - Slack if `args.slack` set (build `WebClient` from `SLACK_BOT_TOKEN` — already validated in step 1),
    - else UC Volume if `args.volume` set,
    - else local (`args.dir` or cwd).

Keep implementation under ~200 lines. If it grows past that, split per-subcommand handlers into `runner/cost.py`, `runner/trend.py`, etc.

- [ ] **Step 4: Run tests — pass**

Run: `uv run pytest tests/test_runner.py -v`
Expected: PASS.

- [ ] **Step 5: End-to-end smoke (parser → runner), no live workspace**

Run: `uv run databricks-finops cost --help`
Expected: help text prints, exit 0.

- [ ] **Step 6: Commit**

```bash
git add databricks_finops_dashboard/runner.py tests/test_runner.py
git commit -m "$(cat <<'EOF'
Wire runner: views → render → export → transport

Co-authored-by: Isaac
EOF
)"
```

---

### Task 28: `configure` subcommand — interactive setup + config persistence

**Files:**
- Modify: `databricks_finops_dashboard/runner.py`
- Create: `databricks_finops_dashboard/config_writer.py`
- Create: `tests/test_config_writer.py`

- [ ] **Step 1: Write the test**

```python
from pathlib import Path
from databricks_finops_dashboard.config_writer import write_warehouse_id

def test_creates_new_toml(tmp_path: Path):
    p = tmp_path / "finops.toml"
    write_warehouse_id(p, "wh-xyz")
    assert 'warehouse_id = "wh-xyz"' in p.read_text()

def test_preserves_existing_keys(tmp_path: Path):
    p = tmp_path / "finops.toml"
    p.write_text('profile = "p"\nwarehouse_id = "old"\n')
    write_warehouse_id(p, "new")
    text = p.read_text()
    assert 'profile = "p"' in text
    assert 'warehouse_id = "new"' in text
    assert 'warehouse_id = "old"' not in text
```

- [ ] **Step 2: Run test — fail**

Run: `uv run pytest tests/test_config_writer.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement `config_writer.py`**

```python
"""Minimal TOML writer for warehouse_id persistence. Preserves other keys."""
from __future__ import annotations

import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore[import-not-found]


def write_warehouse_id(path: Path, warehouse_id: str) -> None:
    data: dict[str, object] = {}
    if path.exists():
        data = dict(tomllib.loads(path.read_text()))
    data["warehouse_id"] = warehouse_id
    lines = []
    for k, v in data.items():
        if isinstance(v, str):
            lines.append(f'{k} = "{v}"')
        elif isinstance(v, list):
            inner = ", ".join(f'"{x}"' if isinstance(x, str) else str(x) for x in v)
            lines.append(f"{k} = [{inner}]")
        else:
            lines.append(f"{k} = {v}")
    path.write_text("\n".join(lines) + "\n")
```

- [ ] **Step 4: Wire `configure` into runner**

In `runner.run`, when `args.subcommand == "configure"`:
- Load current config (if any).
- Build client; list warehouses; run `pick_warehouse_interactive`.
- Persist to the config file path (default: `./finops.toml`).

- [ ] **Step 5: Run tests — pass**

Run: `uv run pytest tests/ -v`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add databricks_finops_dashboard/config_writer.py databricks_finops_dashboard/runner.py tests/test_config_writer.py
git commit -m "$(cat <<'EOF'
Add configure subcommand and TOML warehouse-id persistence

Co-authored-by: Isaac
EOF
)"
```

---

## Phase 7 — Integration, docs, polish

### Task 29: Live integration tests (optional, `--live` flag)

**Files:**
- Create: `tests/integration/__init__.py`
- Create: `tests/integration/test_live.py`
- Create: `tests/integration/conftest.py`

- [ ] **Step 1: Add `--live` opt-in flag**

`tests/integration/conftest.py`:

```python
import os
import pytest

def pytest_addoption(parser):
    parser.addoption("--live", action="store_true", help="Run live Databricks tests")

@pytest.fixture(scope="session")
def live_env(request):
    if not request.config.getoption("--live"):
        pytest.skip("live tests disabled (pass --live to enable)")
    for k in ("DATABRICKS_HOST", "DATABRICKS_TOKEN", "TEST_WAREHOUSE_ID"):
        if not os.getenv(k):
            pytest.fail(f"missing env var {k}")
    return {k: os.environ[k] for k in ("DATABRICKS_HOST", "DATABRICKS_TOKEN", "TEST_WAREHOUSE_ID")}
```

- [ ] **Step 2: Write one end-to-end smoke test per subcommand**

```python
import os
from databricks.sdk import WorkspaceClient
from databricks_finops_dashboard.sql_exec import SqlExecutor
from databricks_finops_dashboard.pricing import resolve_pricing_source
from databricks_finops_dashboard.views.cost import build_cost_rows, build_budget_rows
from databricks_finops_dashboard.views.trend import build_trend_points
from databricks_finops_dashboard.views.audit import run_checks

def test_live_cost(live_env):
    c = WorkspaceClient(host=live_env["DATABRICKS_HOST"], token=live_env["DATABRICKS_TOKEN"])
    ex = SqlExecutor(c, warehouse_id=live_env["TEST_WAREHOUSE_ID"])
    _, table = resolve_pricing_source(ex)
    rows = build_cost_rows(
        ex, price_table=table,
        curr_start="2026-03-19", curr_end="2026-04-17",
        prev_start="2026-02-17", prev_end="2026-03-18",
        start_date="2026-02-17", end_date="2026-04-17",
    )
    assert isinstance(rows, list)  # don't assert content, just that it runs
```

Add analogous smoke tests for `build_trend_points` and each audit check.

- [ ] **Step 3: Run locally if you have a workspace handy**

```bash
export DATABRICKS_HOST=... DATABRICKS_TOKEN=... TEST_WAREHOUSE_ID=...
uv run pytest tests/integration/ --live -v
```

Expected: all PASS against the live workspace. If any query fails due to a schema mismatch, fix the template, re-run snapshot tests, re-commit.

- [ ] **Step 4: Commit**

```bash
git add tests/integration/
git commit -m "$(cat <<'EOF'
Add opt-in --live integration tests

Co-authored-by: Isaac
EOF
)"
```

---

### Task 30: README + usage docs

**Files:**
- Create: `README.md`
- Create: `docs/usage.md`

- [ ] **Step 1: Write README**

Content (written fresh — no lineage to the reference repo's README):

- Project purpose (one paragraph)
- Install (`uv pip install -e .` or `pipx install ...`)
- Quickstart: `databricks-finops configure` then `databricks-finops cost`
- Auth prerequisites: `databricks configure --profile ...` and system-tables access
- Subcommand summary table
- Link to `docs/usage.md` for full flag reference

- [ ] **Step 2: Write usage doc**

Content:
- Full flag reference (table)
- Config-file examples (TOML/YAML/JSON) — paste from spec
- Pricing source explanation
- Audit-check descriptions
- Export + transport combinations
- Troubleshooting (system tables not enabled, missing permissions, etc.)

- [ ] **Step 3: Commit**

```bash
git add README.md docs/usage.md
git commit -m "$(cat <<'EOF'
Add README and usage docs

Co-authored-by: Isaac
EOF
)"
```

---

### Task 31: Final lint / type / test sweep

- [ ] **Step 1: Run ruff, format, mypy, pytest in parallel**

```bash
uv run ruff check . --fix
uv run ruff format .
uv run mypy
uv run pytest -v
```

Fix any issues surfaced. Don't suppress lints — address the underlying code.

- [ ] **Step 2: Commit any fixes**

```bash
git add -u
git commit -m "$(cat <<'EOF'
Final lint and type-check pass

Co-authored-by: Isaac
EOF
)"
```

- [ ] **Step 3: Tag v0.1.0**

```bash
git tag -a v0.1.0 -m "Initial release of databricks-finops-dashboard"
```

Don't push the tag unless the user asks — they'll decide when to publish.

---

## Appendix — Cross-cutting guidance

- **Commit hygiene.** One logical change per commit. The plan breaks each task into a single commit at the end; don't bundle.
- **No unused imports or dead branches.** If you add a module stub (like the audit `NotImplementedError` placeholders in Task 16), the _next_ task (Task 17) must fill them. Never leave stubs merged into the main branch after the phase they belong to.
- **When a test needs a fixture, prefer pytest's `tmp_path` and `capsys` over touching disk/stdout directly.**
- **SQL changes require snapshot updates.** Every edit to a `.sql` template must be followed by `--snapshot-update`. Review the diff before committing.
- **Don't add a `helpers.py` or `utils.py`.** If a helper doesn't have a home, create a new named module for it.
- **If a step fails to make sense given current repo state, STOP and escalate.** The plan assumes a straight-line execution from Task 1; it does not anticipate every divergence.
