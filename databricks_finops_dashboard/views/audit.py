"""Audit-check registry + dispatcher. Failures in one check don't kill others."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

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


def _check_idle_warehouses(
    execu: SqlExecutor,
    *,
    start_date: str,
    end_date: str,
    idle_threshold: float,
    **_: object,
) -> list[AuditFinding]:
    sql = render_query("audit_idle_warehouses", {"workspace_filter": ""})
    raw = execu.query(
        sql,
        params={
            "start_date": start_date,
            "end_date": end_date,
            "max_queries": 5,
            "min_uptime_hours": idle_threshold,
        },
    )
    return [
        AuditFinding(
            check="idle_warehouses",
            severity="medium",
            subject=f"ws={r['workspace_id']} / {r['warehouse_name'] or r['warehouse_id']}",
            detail=(
                f"{r['query_span_hours']}h span, {r['query_count']} queries"
                if r["query_span_hours"] is not None
                else f"—h span, {r['query_count']} queries"
            ),
            metrics={"query_count": float(r["query_count"])},
        )
        for r in raw
    ]


def _check_zero_traffic_serving(
    execu: SqlExecutor,
    *,
    start_date: str,
    end_date: str,
    **_: object,
) -> list[AuditFinding]:
    lookback_days = (date.fromisoformat(end_date) - date.fromisoformat(start_date)).days or 7
    sql = render_query("audit_zero_traffic_serving", {"workspace_filter": ""})
    raw = execu.query(sql, params={"lookback_days": lookback_days})
    return [
        AuditFinding(
            check="zero_traffic_serving",
            severity="info",
            subject=f"ws={r['workspace_id']} / {r['endpoint_name']}",
            detail=f"0 requests; last seen {r['last_request_time'] or 'never'}",
            metrics={},
        )
        for r in raw
    ]


def _check_photon_eligible(
    execu: SqlExecutor,
    *,
    price_table: str,
    start_date: str,
    end_date: str,
    **_: object,
) -> list[AuditFinding]:
    sql = render_query(
        "audit_photon_eligible",
        {"price_table": price_table, "workspace_filter": "", "tag_filter": ""},
    )
    raw = execu.query(sql, params={"start_date": start_date, "end_date": end_date})
    return [
        AuditFinding(
            check="photon_eligible",
            severity="medium",
            subject=f"ws={r['workspace_id']} / {r['product']} / {r['sku_name']}",
            detail=f"{float(r['dbus']):,.1f} DBUs (${float(r['cost']):,.2f}) without Photon",
            metrics={"dbus": float(r["dbus"]), "cost": float(r["cost"])},
        )
        for r in raw
    ]


def _check_failed_jobs(
    execu: SqlExecutor,
    *,
    price_table: str,
    start_date: str,
    end_date: str,
    **_: object,
) -> list[AuditFinding]:
    sql = render_query(
        "audit_failed_jobs",
        {"price_table": price_table, "workspace_filter": "", "tag_filter": ""},
    )
    raw = execu.query(sql, params={"start_date": start_date, "end_date": end_date})
    return [
        AuditFinding(
            check="failed_jobs",
            severity="medium",
            subject=f"ws={r['workspace_id']} / {r['job_name'] or r['job_id']} / run={r['run_id']}",
            detail=f"termination={r['termination_code']} cost=${float(r['run_cost']):,.2f}",
            metrics={"run_cost": float(r["run_cost"])},
        )
        for r in raw
    ]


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
