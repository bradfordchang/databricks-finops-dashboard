"""Single-JSON dashboard dump."""

from __future__ import annotations

import json
from typing import Any


def dashboard_to_json(
    *,
    run_meta: dict[str, Any],
    cost_rows: list[dict[str, Any]],
    budget_rows: list[dict[str, Any]],
    trend_points: list[dict[str, Any]],
    audit_findings: list[dict[str, Any]],
) -> bytes:
    payload = {
        "run": run_meta,
        "cost": cost_rows,
        "budget": budget_rows,
        "trend": trend_points,
        "audit": audit_findings,
    }
    return json.dumps(payload, indent=2, default=str).encode("utf-8")
