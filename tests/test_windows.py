from datetime import date

from databricks_finops_dashboard.windows import derive_trend_window, derive_windows


def test_integer_days() -> None:
    curr_start, curr_end, prev_start, prev_end = derive_windows(30, today=date(2026, 4, 17))
    assert curr_end == date(2026, 4, 17)
    assert curr_start == date(2026, 3, 19)
    assert prev_end == date(2026, 3, 18)
    assert prev_start == date(2026, 2, 17)


def test_last_month() -> None:
    curr_start, curr_end, prev_start, prev_end = derive_windows(
        "last-month", today=date(2026, 4, 17)
    )
    assert curr_start == date(2026, 3, 1)
    assert curr_end == date(2026, 3, 31)
    assert prev_start == date(2026, 2, 1)
    assert prev_end == date(2026, 2, 28)


def test_default_is_30_days() -> None:
    w = derive_windows(None, today=date(2026, 4, 17))
    assert (w[1] - w[0]).days == 29  # inclusive 30-day window


def test_trend_window_six_months_default() -> None:
    start, end = derive_trend_window(today=date(2026, 4, 18))
    assert end == date(2026, 4, 18)
    assert start == date(2025, 11, 1)


def test_trend_window_crosses_year_boundary() -> None:
    start, end = derive_trend_window(today=date(2026, 2, 15))
    assert end == date(2026, 2, 15)
    assert start == date(2025, 9, 1)


def test_trend_window_respects_months_param() -> None:
    start, _ = derive_trend_window(today=date(2026, 4, 18), months=3)
    assert start == date(2026, 2, 1)
