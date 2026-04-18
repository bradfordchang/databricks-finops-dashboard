"""Orchestrate config merge → client build → warehouse → SQL → render → export → transport."""

from __future__ import annotations

import os
from argparse import Namespace
from pathlib import Path
from typing import Any

from rich.console import Console

from .auth import build_client
from .config import load_config_file, merge_config
from .config_writer import write_warehouse_id
from .export.csv import audit_to_csv, cost_to_csv, trend_to_csv
from .export.json import dashboard_to_json
from .export.pdf import dashboard_to_pdf
from .pricing import resolve_pricing_source
from .render.bars import trend_bars
from .render.tables import audit_table, budget_table, cost_table
from .sql_exec import SqlExecutor
from .transport.local import LocalTransport
from .transport.slack import SlackTransport
from .transport.volume import VolumeTransport
from .views.audit import CHECKS, run_checks
from .views.cost import build_budget_rows, build_cost_rows
from .views.trend import build_trend_points
from .warehouse import list_warehouses, pick_warehouse_interactive, validate_warehouse
from .windows import derive_trend_window, derive_windows


def run(args: Namespace) -> int:  # noqa: C901 — orchestration is inherently branchy
    # ── configure subcommand — early return before fail-fast checks ───────────
    if args.subcommand == "configure":
        client = build_client(getattr(args, "profile", None))
        warehouses = list_warehouses(client)
        picked_wh = pick_warehouse_interactive(warehouses)
        config_path = (
            Path(args.config_file) if getattr(args, "config_file", None) else Path("finops.toml")
        )
        write_warehouse_id(config_path, picked_wh)
        console = Console()
        console.print(f"Saved warehouse_id={picked_wh} to {config_path}")
        return 0

    # ── Step 1: fail-fast arg validation ──────────────────────────────────────
    if getattr(args, "slack", None) and not os.environ.get("SLACK_BOT_TOKEN"):
        raise SystemExit("--slack requires SLACK_BOT_TOKEN env var")

    if getattr(args, "report_type", None) and not getattr(args, "report_name", None):
        raise SystemExit("--report-type requires --report-name")

    # ── Step 2: config merge ───────────────────────────────────────────────────
    cfg: dict[str, Any] = {}
    if getattr(args, "config_file", None):
        file_cfg = load_config_file(args.config_file)
        cli_cfg = {k: v for k, v in vars(args).items() if v is not None}
        cfg = merge_config(file_cfg, cli_cfg)
    else:
        cfg = {k: v for k, v in vars(args).items() if v is not None}

    # ── Step 3: build client ───────────────────────────────────────────────────
    client = build_client(getattr(args, "profile", None))

    # ── Step 4: warehouse resolution ──────────────────────────────────────────
    warehouse_id: str = (
        getattr(args, "warehouse_id", None)
        or cfg.get("warehouse_id")
        or pick_warehouse_interactive(list_warehouses(client))
    )

    # ── Step 5: validate warehouse ────────────────────────────────────────────
    validate_warehouse(client, warehouse_id)

    # ── Step 6: build SqlExecutor ─────────────────────────────────────────────
    execu = SqlExecutor(client, warehouse_id)

    # ── Step 7: resolve pricing source ────────────────────────────────────────
    _, price_table = resolve_pricing_source(execu, getattr(args, "pricing", "auto"))

    # ── Step 8: derive windows ────────────────────────────────────────────────
    curr_start_d, curr_end_d, prev_start_d, prev_end_d = derive_windows(
        getattr(args, "time_range", None)
    )
    curr_start = curr_start_d.isoformat()
    curr_end = curr_end_d.isoformat()
    prev_start = prev_start_d.isoformat()
    prev_end = prev_end_d.isoformat()
    start_date = prev_start  # full window
    end_date = curr_end

    # ── Step 9: resolve filter inputs ─────────────────────────────────────────
    tag_filters: dict[str, str] = getattr(args, "tag", None) or {}
    workspace_ids: list[str] | None = None
    if getattr(args, "workspaces", None):
        from .queries.loader import render_query

        ws_sql = render_query("workspaces_lookup", {})
        ws_rows = execu.query(ws_sql, params={})
        id_map: dict[str, str] = {}
        for row in ws_rows:
            wid = str(row["workspace_id"])
            wname = str(row.get("workspace_name") or "")
            id_map[wid] = wid
            if wname:
                id_map[wname] = wid
        resolved: list[str] = []
        for name in args.workspaces:
            if name not in id_map:
                raise SystemExit(f"unknown workspace: {name}")
            resolved.append(id_map[name])
        workspace_ids = resolved

    # ── Step 10: dispatch by subcommand ───────────────────────────────────────
    console = Console()

    cost_rows: list[Any] = []
    budget_rows: list[Any] = []
    trend_points: list[Any] = []
    audit_findings: list[Any] = []

    if args.subcommand == "cost":
        cost_rows = build_cost_rows(
            execu,
            price_table=price_table,
            curr_start=curr_start,
            curr_end=curr_end,
            prev_start=prev_start,
            prev_end=prev_end,
            start_date=start_date,
            end_date=end_date,
            group_by=getattr(args, "group_by", None),
            workspace_ids=workspace_ids,
            tag_filters=tag_filters,
        )
        budget_rows = build_budget_rows(
            execu,
            price_table=price_table,
            start_date=start_date,
            end_date=end_date,
            workspace_ids=workspace_ids,
            tag_filters=tag_filters,
        )
        console.print("Cost by workspace")
        console.print(cost_table(cost_rows))
        if budget_rows:
            console.print(budget_table(budget_rows))

    elif args.subcommand == "trend":
        trend_start_d, trend_end_d = derive_trend_window()
        trend_points = build_trend_points(
            execu,
            price_table=price_table,
            start_date=trend_start_d.isoformat(),
            end_date=trend_end_d.isoformat(),
            workspace_ids=workspace_ids,
            tag_filters=tag_filters,
        )
        console.print(trend_bars(trend_points))

    elif args.subcommand == "audit":
        checks: list[str] = getattr(args, "checks", None) or list(CHECKS.keys())
        spike_threshold: float = getattr(args, "spike_threshold", 25.0) or 25.0
        idle_threshold: float = getattr(args, "idle_threshold", 24.0) or 24.0
        audit_findings = run_checks(
            execu,
            checks=checks,
            price_table=price_table,
            start_date=start_date,
            end_date=end_date,
            spike_threshold=spike_threshold,
            idle_threshold=idle_threshold,
        )
        console.print(audit_table(audit_findings))

    # ── Step 11: export / transport ───────────────────────────────────────────
    report_type: list[str] = getattr(args, "report_type", None) or []
    report_name: str | None = getattr(args, "report_name", None)

    if report_type and report_name:
        sub = args.subcommand
        slack_ch: str | None = getattr(args, "slack", None)
        volume_path: str | None = getattr(args, "volume", None)
        out_dir: str | None = getattr(args, "dir", None)

        if slack_ch:
            from slack_sdk import WebClient

            slack_client = WebClient(token=os.environ["SLACK_BOT_TOKEN"])
            transport: Any = SlackTransport(slack_client, slack_ch)
        elif volume_path:
            transport = VolumeTransport(client, volume_path)
        else:
            transport = LocalTransport(out_dir or ".")

        for fmt in report_type:
            if fmt == "csv":
                if sub == "cost":
                    blob = cost_to_csv(cost_rows)
                elif sub == "trend":
                    blob = trend_to_csv(trend_points)
                elif sub == "audit":
                    blob = audit_to_csv(audit_findings)
                else:
                    continue
                transport.put(f"{report_name}_{sub}.csv", blob)
            elif fmt == "json":
                blob = dashboard_to_json(
                    run_meta={"subcommand": sub, "price_table": price_table},
                    cost_rows=cost_rows,
                    budget_rows=budget_rows,
                    trend_points=trend_points,
                    audit_findings=audit_findings,
                )
                transport.put(f"{report_name}_{sub}.json", blob)
            elif fmt == "pdf":
                blob = dashboard_to_pdf(
                    title=report_name,
                    run_meta={"subcommand": sub, "price_table": price_table},
                    cost_rows=cost_rows,
                    budget_rows=budget_rows,
                    trend_points=trend_points,
                    audit_findings=audit_findings,
                )
                transport.put(f"{report_name}_{sub}.pdf", blob)

    return 0
