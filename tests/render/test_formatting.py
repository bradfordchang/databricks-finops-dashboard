from databricks_finops_dashboard.render.formatting import fmt_delta, fmt_money


def test_fmt_money_zero() -> None:
    assert fmt_money(0) == "$0.00"


def test_fmt_money_thousand_separator() -> None:
    assert fmt_money(1234567.89) == "$1,234,567.89"


def test_fmt_delta_positive() -> None:
    assert fmt_delta(25.5) == "⬆ 25.50%"


def test_fmt_delta_negative() -> None:
    assert fmt_delta(-10.0) == "⬇ 10.00%"


def test_fmt_delta_zero() -> None:
    assert fmt_delta(0.0) == "➡ 0.00%"


def test_fmt_delta_none() -> None:
    assert fmt_delta(None) == "—"
