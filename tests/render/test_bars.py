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
