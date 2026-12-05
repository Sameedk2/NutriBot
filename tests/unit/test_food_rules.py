"""Nutrient sanity rules and the shape of the seed catalogue."""

import pytest

from app.core.exceptions import BusinessRuleError
from app.data.indian_foods import INDIAN_FOODS
from app.services.food_seed import check_catalogue
from app.services.food_service import validate_nutrition


def check(**overrides: float | None) -> None:
    values: dict[str, float | None] = {
        "calories": 130,
        "protein_g": 2.7,
        "carbohydrates_g": 28,
        "fat_g": 0.3,
        "fiber_g": 0.4,
        "sugar_g": None,
    }
    validate_nutrition(**{**values, **overrides})  # type: ignore[arg-type]


def test_realistic_food_passes() -> None:
    check()


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        (
            {"protein_g": 60, "carbohydrates_g": 40, "fat_g": 20, "calories": 800},
            "FOOD_MACROS_EXCEED_WEIGHT",
        ),
        ({"sugar_g": 30}, "FOOD_SUGAR_EXCEEDS_CARBS"),
        ({"fiber_g": 30}, "FOOD_FIBER_EXCEEDS_CARBS"),
        ({"calories": 600}, "FOOD_ENERGY_INCONSISTENT"),
        ({"calories": 0}, "FOOD_ENERGY_INCONSISTENT"),
    ],
)
def test_impossible_nutrition_is_rejected(overrides: dict[str, float], code: str) -> None:
    with pytest.raises(BusinessRuleError) as exc:
        check(**overrides)
    assert exc.value.code == code


def test_water_like_foods_are_allowed() -> None:
    check(calories=2, protein_g=0.1, carbohydrates_g=0, fat_g=0, fiber_g=0, sugar_g=0)


def test_seed_catalogue_is_consistent_and_large_enough() -> None:
    assert len(INDIAN_FOODS) >= 150
    check_catalogue(INDIAN_FOODS)  # no duplicate ids, every row passes the nutrient rules
    for food in INDIAN_FOODS:
        assert food.serving_size > 0 and food.grams_per_serving > 0
        assert len(food.name) <= 255 and len(food.serving_unit) <= 20
        assert len(f"in-{food.slug}") <= 100


def test_seed_catalogue_covers_staples_the_spec_calls_out() -> None:
    names = " ".join(f.name.lower() for f in INDIAN_FOODS)
    for word in ("roti", "rice", "dal", "paneer", "rajma", "chole"):
        assert word in names
