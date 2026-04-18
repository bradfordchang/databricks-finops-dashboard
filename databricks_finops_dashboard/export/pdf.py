"""PDF export using reportlab. Simple: title + metadata + tables + trend bars."""

from __future__ import annotations

import io
from typing import Any

from reportlab.lib import colors  # type: ignore[import-untyped]
from reportlab.lib.pagesizes import letter  # type: ignore[import-untyped]
from reportlab.lib.styles import getSampleStyleSheet  # type: ignore[import-untyped]
from reportlab.platypus import (  # type: ignore[import-untyped]
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _rows_to_table(header: list[str], rows: list[list[Any]]) -> Table:
    data = [header, *rows]
    t = Table(data, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )
    return t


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
    # DRIFT: BudgetRow is narrowed to {policy_id, period_cost}; policy name /
    # budget-amount / pct-used resolution is deferred pending Budget Policy REST API.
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
        story += [
            _rows_to_table(header, [_cost_row(r, dim_keys) for r in cost_rows]),
            Spacer(1, 12),
        ]

    if budget_rows:
        story += [Paragraph("Budget", styles["Heading2"])]
        story += [
            _rows_to_table(
                ["Policy", "Period cost"],
                [[r["policy_id"], f"${r['period_cost']:,.2f}"] for r in budget_rows],
            ),
            Spacer(1, 12),
        ]

    if trend_points:
        story += [Paragraph("6-month trend", styles["Heading2"])]
        story += [
            _rows_to_table(
                ["Month", "Cost"],
                [[p["month"], f"${p['cost']:,.2f}"] for p in trend_points],
            ),
            Spacer(1, 12),
        ]

    if audit_findings:
        story += [Paragraph("Audit findings", styles["Heading2"])]
        story += [
            _rows_to_table(
                ["Check", "Severity", "Subject", "Detail"],
                [[f["check"], f["severity"], f["subject"], f["detail"]] for f in audit_findings],
            )
        ]

    doc.build(story)
    return buf.getvalue()
