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
