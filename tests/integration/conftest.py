from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="session")
def live_env(request: pytest.FixtureRequest) -> dict[str, str]:
    if not request.config.getoption("--live"):
        pytest.skip("live tests disabled (pass --live to enable)")
    for k in ("DATABRICKS_HOST", "DATABRICKS_TOKEN", "TEST_WAREHOUSE_ID"):
        if not os.getenv(k):
            pytest.fail(f"missing env var {k}")
    return {k: os.environ[k] for k in ("DATABRICKS_HOST", "DATABRICKS_TOKEN", "TEST_WAREHOUSE_ID")}
