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
