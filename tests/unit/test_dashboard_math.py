from datetime import date, timedelta

from app.services.dashboard_math import average, days_on_target, logging_streak

END = date(2026, 10, 10)


def days(*offsets: int) -> list[date]:
    return [END - timedelta(days=o) for o in offsets]


def test_streak_counts_back_from_the_end_day() -> None:
    assert logging_streak(days(0, 1, 2), END) == 3
    assert logging_streak(days(0, 1, 2, 4), END) == 3  # a gap ends it
    assert logging_streak(days(0), END) == 1
    assert logging_streak([], END) == 0


def test_an_unlogged_day_in_progress_does_not_break_the_streak() -> None:
    assert logging_streak(days(1, 2, 3), END) == 3
    assert logging_streak(days(2, 3), END) == 0  # yesterday also missed: really broken


def test_streak_ignores_future_and_old_unconnected_days() -> None:
    assert logging_streak(days(0, 1, 30, -1), END) == 2


def test_days_on_target_uses_a_ten_percent_band() -> None:
    assert days_on_target([1800, 2000, 2200], 2000) == 3  # edges are inclusive
    assert days_on_target([1799, 2201, 1000], 2000) == 0
    assert days_on_target([], 2000) == 0
    assert days_on_target([2000], 0) is None


def test_average() -> None:
    assert average([2000, 2100, 1900]) == 2000.0
    assert average([1, 2]) == 1.5
    assert average([]) is None
