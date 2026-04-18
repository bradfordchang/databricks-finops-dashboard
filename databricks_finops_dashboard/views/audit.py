"""Audit-check registry + dispatcher. Failures in one check don't kill others."""

from __future__ import annotations

from collections.abc import Callable

from ..queries.loader import render_query
from ..sql_exec import SqlExecutor
from ..types import AuditFinding


def _check_cost_spikes(
    execu: SqlExecutor,
    *,
    price_table: str,
    start_date: str,
    end_date: str,
    spike_threshold: float,
    idle_threshold: float,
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
        sql,
        params={
            "threshold": spike_threshold,
            "start_date": start_date,
            "end_date": end_date,
        },
    )
    out: list[AuditFinding] = []
    for r in raw:
        pct = float(r["pct_change"])
        curr = float(r["weekly_cost"])
        prev = float(r["prev_week"])
        out.append(
            AuditFinding(
                check="cost_spikes",
                severity="high" if pct >= 1.5 * spike_threshold else "medium",
                subject=f"ws={r['workspace_id']} / {r['product']} / week={r['week']}",
                detail=f"+{pct:.1f}% week over week (${prev:,.2f} → ${curr:,.2f})",
                metrics={"pct_change": pct, "current": curr, "previous": prev},
            )
        )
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
                    execu=execu,
                    price_table=price_table,
                    start_date=start_date,
                    end_date=end_date,
                    spike_threshold=spike_threshold,
                    idle_threshold=idle_threshold,
                )
            )
        except NotImplementedError:
            raise
        except Exception as e:  # noqa: BLE001 — dispatcher catches everything by design
            findings.append(
                AuditFinding(
                    check=name,
                    severity="info",
                    subject=name,
                    detail=f"Check failed: {e}",
                    metrics={},
                )
            )
    return findings
