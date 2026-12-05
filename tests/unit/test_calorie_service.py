"""Calculator tests with literal, hand-computed expectations."""

from datetime import date
from itertools import product

import pytest

from app.models.enums import ActivityLevel, Goal, Sex
from app.services.calorie_service import (
    CALORIE_FLOOR,
    BodyMetrics,
    ManualTargets,
    RuleViolation,
    calculate_age,
    calculate_water_target_ml,
    recommend_targets,
    round_half_up,
    validate_manual_targets,
)

TODAY = date(2026, 10, 3)


def metrics(**overrides: object) -> BodyMetrics:
    base: dict[str, object] = {
        "sex": Sex.MALE,
        "date_of_birth": date(1996, 10, 3),
        "height_cm": 175.0,
        "weight_kg": 80.0,
        "activity_level": ActivityLevel.MODERATE,
        "goal": Goal.FAT_LOSS,
    }
    return BodyMetrics(**{**base, **overrides})  # type: ignore[arg-type]


def test_male_fat_loss_matches_hand_calculation() -> None:
    rec = recommend_targets(metrics(), TODAY)
    assert (rec.age, rec.bmi, rec.bmr, rec.tdee) == (30, 26.1, 1749, 2711)
    t = rec.targets
    assert (t.calories, t.protein_g, t.carbohydrates_g, t.fat_g, t.water_ml) == (
        2170,
        160,
        248,
        60,
        2800,
    )
    assert rec.advisories == ()


def test_female_maintenance_matches_hand_calculation() -> None:
    rec = recommend_targets(
        metrics(
            sex=Sex.FEMALE,
            date_of_birth=date(1998, 10, 3),
            height_cm=165.0,
            weight_kg=60.0,
            activity_level=ActivityLevel.LIGHT,
            goal=Goal.MAINTENANCE,
        ),
        TODAY,
    )
    assert (rec.bmr, rec.tdee) == (1330, 1829)
    t = rec.targets
    assert (t.calories, t.protein_g, t.carbohydrates_g, t.fat_g, t.water_ml) == (
        1830,
        96,
        247,
        51,
        2100,
    )


def test_unspecified_sex_sits_between_male_and_female() -> None:
    male, female, other = (
        recommend_targets(metrics(sex=s, goal=Goal.MAINTENANCE), TODAY).bmr
        for s in (Sex.MALE, Sex.FEMALE, Sex.UNSPECIFIED)
    )
    assert female < other < male
    assert abs(other - (male + female) / 2) <= 1  # each BMR is rounded independently


def test_calorie_floor_binds_and_is_reported() -> None:
    rec = recommend_targets(
        metrics(
            sex=Sex.FEMALE,
            height_cm=150.0,
            weight_kg=45.0,
            date_of_birth=date(1946, 1, 1),
            activity_level=ActivityLevel.SEDENTARY,
            goal=Goal.MAINTENANCE,
        ),
        TODAY,
    )
    assert rec.targets.calories == CALORIE_FLOOR[Sex.FEMALE]
    assert "CALORIE_FLOOR_APPLIED" in {a.code for a in rec.advisories}


def test_protein_is_capped_at_35_percent_of_calories() -> None:
    rec = recommend_targets(
        metrics(
            weight_kg=140.0,
            height_cm=160.0,
            sex=Sex.FEMALE,
            activity_level=ActivityLevel.SEDENTARY,
            goal=Goal.FAT_LOSS,
        ),
        TODAY,
    )
    assert rec.targets.protein_g * 4 <= 0.35 * rec.targets.calories + 2
    assert "PROTEIN_CAPPED" in {a.code for a in rec.advisories}


@pytest.mark.parametrize(
    ("value", "step", "expected"),
    [
        (2.5, 1, 3),
        (3.5, 1, 4),
        (247.5, 1, 248),
        (2168.45, 10, 2170),
        (2165.0, 10, 2170),
        (2164.9, 10, 2160),
    ],
)
def test_round_half_up(value: float, step: int, expected: int) -> None:
    assert round_half_up(value, step) == expected


def test_age_birthday_edges_and_leap_day() -> None:
    assert calculate_age(date(2000, 10, 3), date(2026, 10, 3)) == 26
    assert calculate_age(date(2000, 10, 4), date(2026, 10, 3)) == 25
    assert calculate_age(date(2000, 2, 29), date(2026, 2, 28)) == 25
    assert calculate_age(date(2000, 2, 29), date(2026, 3, 1)) == 26


def test_under_18_is_refused_and_exactly_18_is_accepted() -> None:
    with pytest.raises(RuleViolation) as exc:
        recommend_targets(metrics(date_of_birth=date(2008, 10, 4)), TODAY)
    assert exc.value.code == "AGE_NOT_SUPPORTED"
    assert recommend_targets(metrics(date_of_birth=date(2008, 10, 3)), TODAY).age == 18


def test_future_and_implausible_dob_refused() -> None:
    for dob in (date(2027, 1, 1), date(1890, 1, 1)):
        with pytest.raises(RuleViolation) as exc:
            recommend_targets(metrics(date_of_birth=dob), TODAY)
        assert exc.value.code == "INVALID_DATE_OF_BIRTH"


def test_fat_loss_refused_when_underweight_but_maintenance_allowed() -> None:
    underweight = {"weight_kg": 50.0, "height_cm": 175.0}  # BMI 16.3
    with pytest.raises(RuleViolation) as exc:
        recommend_targets(metrics(**underweight), TODAY)
    assert exc.value.code == "GOAL_NOT_SAFE"
    recommend_targets(metrics(goal=Goal.MAINTENANCE, **underweight), TODAY)


def test_underweight_target_weight_refused() -> None:
    with pytest.raises(RuleViolation) as exc:
        recommend_targets(metrics(target_weight_kg=50.0), TODAY)
    assert exc.value.code == "UNSAFE_TARGET_WEIGHT"


def test_goal_target_mismatch_is_only_an_advisory() -> None:
    rec = recommend_targets(metrics(target_weight_kg=90.0), TODAY)
    assert [a.code for a in rec.advisories] == ["GOAL_TARGET_MISMATCH"]
    rec = recommend_targets(metrics(goal=Goal.MUSCLE_GAIN, target_weight_kg=70.0), TODAY)
    assert [a.code for a in rec.advisories] == ["GOAL_TARGET_MISMATCH"]


def test_goal_ordering_and_activity_monotonic() -> None:
    cal = {g: recommend_targets(metrics(goal=g), TODAY).targets.calories for g in Goal}
    assert cal[Goal.FAT_LOSS] < cal[Goal.MAINTENANCE] < cal[Goal.MUSCLE_GAIN]
    levels = [
        recommend_targets(metrics(activity_level=a, goal=Goal.MAINTENANCE), TODAY).tdee
        for a in (
            ActivityLevel.SEDENTARY,
            ActivityLevel.LIGHT,
            ActivityLevel.MODERATE,
            ActivityLevel.VERY_ACTIVE,
            ActivityLevel.ATHLETE,
        )
    ]
    assert levels == sorted(levels) and len(set(levels)) == 5


def test_water_target_rounding_and_clamps() -> None:
    assert calculate_water_target_ml(80) == 2800
    assert calculate_water_target_ml(30) == 1500
    assert calculate_water_target_ml(300) == 5000


def test_grid_invariants() -> None:
    for sex, activity, goal, weight, height in product(
        Sex, ActivityLevel, Goal, (45.0, 70.0, 110.0, 160.0), (150.0, 175.0, 200.0)
    ):
        try:
            rec = recommend_targets(
                metrics(
                    sex=sex, activity_level=activity, goal=goal, weight_kg=weight, height_cm=height
                ),
                TODAY,
            )
        except RuleViolation:
            continue
        t = rec.targets
        assert t.calories >= CALORIE_FLOOR[sex]
        assert t.carbohydrates_g >= 0 and t.protein_g > 0 and t.fat_g > 0
        assert abs(t.protein_g * 4 + t.carbohydrates_g * 4 + t.fat_g * 9 - t.calories) <= 20
        assert (
            recommend_targets(
                metrics(
                    sex=sex, activity_level=activity, goal=goal, weight_kg=weight, height_cm=height
                ),
                TODAY,
            )
            == rec
        )


def test_manual_targets_validation() -> None:
    ok = ManualTargets(calories=2000, protein_g=150, carbohydrates_g=200, fat_g=65)
    assert validate_manual_targets(ok, Sex.MALE) == []
    with pytest.raises(RuleViolation) as exc:
        validate_manual_targets(ManualTargets(900, 50, 100, 30), Sex.MALE)
    assert exc.value.code == "CALORIE_TARGET_TOO_LOW"
    with pytest.raises(RuleViolation) as exc:
        validate_manual_targets(ManualTargets(2000, 50, 50, 10), Sex.MALE)
    assert exc.value.code == "MACROS_INCONSISTENT"
    low = ManualTargets(calories=1100, protein_g=80, carbohydrates_g=120, fat_g=35)
    assert [a.code for a in validate_manual_targets(low, Sex.MALE)] == ["BELOW_RECOMMENDED_MINIMUM"]
