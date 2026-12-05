"""Trend and MET maths with hand-computed expectations."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.exceptions import BusinessRuleError
from app.services.exercise_math import ACTIVITIES, estimate_calories
from app.services.exercise_service import check_entered_calories
from app.services.weight_trend import DailyWeight, progress_percent, smooth, weekly_rate_kg

D0 = date(2026, 10, 1)


def day(offset: int, kg: float) -> DailyWeight:
    return DailyWeight(D0 + timedelta(days=offset), kg)


def test_first_reading_seeds_the_trend() -> None:
    assert smooth([day(0, 80)])[0].trend_kg == 80


def test_consecutive_days_move_the_trend_by_ten_percent_of_the_gap() -> None:
    points = smooth([day(0, 80), day(1, 79)])
    assert [p.trend_kg for p in points] == [80, 79.9]  # 80 + 0.1 * (79 - 80)


def test_a_gap_gives_the_new_reading_more_weight() -> None:
    # 3 days apart: weight = 1 - 0.9^3 = 0.271; 80 + 0.271 * (77 - 80) = 79.187
    assert smooth([day(0, 80), day(3, 77)])[1].trend_kg == 79.19


def test_trend_smooths_a_noisy_spike() -> None:
    points = smooth([day(i, kg) for i, kg in enumerate([80, 80, 83, 80, 80])])
    assert max(abs(p.trend_kg - 80) for p in points) < 0.5


def test_empty_series() -> None:
    assert smooth([]) == []
    assert weekly_rate_kg([]) is None


def test_weekly_rate_is_the_least_squares_slope() -> None:
    assert weekly_rate_kg([day(0, 80), day(3, 79.5), day(7, 79)]) == pytest.approx(-0.99, abs=0.02)
    assert weekly_rate_kg([day(i, 80 - i * 0.1) for i in range(0, 15, 2)]) == -0.7
    assert weekly_rate_kg([day(0, 70), day(7, 71), day(14, 72)]) == 1.0


def test_weekly_rate_needs_enough_data() -> None:
    assert weekly_rate_kg([day(0, 80), day(10, 79)]) is None  # two points
    assert weekly_rate_kg([day(0, 80), day(2, 79.9), day(4, 79.8)]) is None  # under a week


@pytest.mark.parametrize(
    ("start", "current", "target", "expected"),
    [
        (80, 77, 70, 30.0),
        (80, 85, 70, 0.0),  # moved the wrong way
        (80, 65, 70, 100.0),  # overshot
        (60, 63, 70, 30.0),  # gaining towards a higher target
        (70, 70, 70, None),  # already at target
    ],
)
def test_progress_percent(
    start: float, current: float, target: float, expected: float | None
) -> None:
    assert progress_percent(start, current, target) == expected


def test_met_estimate_matches_the_formula() -> None:
    assert estimate_calories(ACTIVITIES["running_10kmh"], 70, 30) == Decimal("343.0")
    assert estimate_calories(ACTIVITIES["walking_brisk"], 80, 45) == Decimal("258.0")
    assert estimate_calories(ACTIVITIES["yoga"], 61.3, 20) == Decimal("51.1")  # 51.083 -> 51.1


def test_every_activity_has_a_sane_met() -> None:
    assert len(ACTIVITIES) >= 25
    assert all(1.0 <= a.met <= 15.0 and a.key == k for k, a in ACTIVITIES.items())


def test_implausible_entered_calories_are_refused() -> None:
    check_entered_calories(300, 30)
    check_entered_calories(1200, 30)  # 40 kcal/min is the ceiling
    with pytest.raises(BusinessRuleError) as exc:
        check_entered_calories(1000, 10)
    assert exc.value.code == "CALORIES_IMPLAUSIBLE"
