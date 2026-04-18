"""Derive (curr_start, curr_end, prev_start, prev_end) from --time-range."""

from __future__ import annotations

from datetime import date, timedelta


def derive_windows(
    time_range: int | str | None, today: date | None = None
) -> tuple[date, date, date, date]:
    today = today or date.today()
    if time_range is None:
        time_range = 30
    if isinstance(time_range, str) and time_range.lower() == "last-month":
        # First day of last month
        first_of_this = today.replace(day=1)
        last_month_end = first_of_this - timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)
        prev_end = last_month_start - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
        return (last_month_start, last_month_end, prev_start, prev_end)
    days = int(time_range)
    curr_end = today
    curr_start = today - timedelta(days=days - 1)
    prev_end = curr_start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)
    return (curr_start, curr_end, prev_start, prev_end)


def derive_trend_window(today: date | None = None, months: int = 6) -> tuple[date, date]:
    """Return (start_date, end_date) covering the last `months` calendar months.

    end_date is today. start_date is the first day of the month that is `months - 1`
    calendar months before today's month — so grouping by `date_trunc('MONTH', ...)`
    yields exactly `months` buckets.
    """
    today = today or date.today()
    year = today.year
    month = today.month - (months - 1)
    while month <= 0:
        month += 12
        year -= 1
    return (date(year, month, 1), today)
