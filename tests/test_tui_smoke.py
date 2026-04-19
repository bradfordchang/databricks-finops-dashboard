"""Headless smoke tests for the Textual TUI.

Covers the spec's self-verify checklist:
- CostApp imports cleanly.
- Running the app against the fixture (no network) renders the cost table.
- A bogus --warehouse-id shows the error state, not a stack trace.

These tests drive the app with Textual's own `App.run_test()` pilot via
`asyncio.run`, so we don't need pytest-asyncio as a test dep.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from databricks_finops_dashboard.tui.app import CostApp, build_app
from databricks_finops_dashboard.tui.data import CostDataset, load_fixture


def test_cost_app_imports() -> None:
    """Spec requirement: import test must succeed."""
    assert CostApp is not None


def test_build_app_constructs() -> None:
    app = build_app(profile=None, warehouse_id="fake-id")
    assert isinstance(app, CostApp)


def test_load_fixture_shapes_rows() -> None:
    ds = load_fixture()
    assert isinstance(ds, CostDataset)
    assert ds.source == "fixture"
    assert len(ds.rows) > 0
    # Per fixture, VECTOR_SEARCH has delta_pct=null (div-by-zero).
    v = [r for r in ds.rows if r.key == "VECTOR_SEARCH"]
    assert v and v[0].delta_pct is None


def test_app_renders_fixture_when_auth_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """The app should render fixture rows even when auth fails.

    Exercises the spec's "live queries fail → fallback to fixture" path
    without touching the network.
    """

    def _fake_build_client(profile: str | None) -> Any:
        raise Exception("no network in test")

    monkeypatch.setattr("databricks_finops_dashboard.tui.app.build_client", _fake_build_client)

    async def _run() -> None:
        app = build_app(profile=None, warehouse_id="bogus-warehouse-id")
        async with app.run_test() as pilot:
            # Let on_mount + the to_thread auth failure play out.
            await pilot.pause()
            await pilot.pause()
            assert app._dataset is not None
            assert app._dataset.source == "fixture"
            assert len(app._dataset.rows) > 0
            # Cycle group-by — must not crash.
            await pilot.press("g")
            await pilot.pause()
            # Cycle time-range — must not crash.
            await pilot.press("t")
            await pilot.pause()
            # Open detail pane.
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("q")

    asyncio.run(_run())


def test_bogus_warehouse_does_not_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reviewer passes a bogus --warehouse-id to capture the error state.

    We simulate AuthError here (the auth step fails before we ever call the
    warehouse). The app must render something (error or fixture), not crash.
    """
    from databricks_finops_dashboard.auth import AuthError

    def _fake_build_client(profile: str | None) -> Any:
        raise AuthError("bogus warehouse / no auth configured")

    monkeypatch.setattr("databricks_finops_dashboard.tui.app.build_client", _fake_build_client)

    async def _run() -> None:
        app = build_app(profile=None, warehouse_id="nope")
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.pause()
            # Either an error banner or a fallback dataset — never a crash.
            assert app.is_running
            ds = app._dataset
            assert ds is None or ds.source == "fixture"
            await pilot.press("q")

    asyncio.run(_run())
