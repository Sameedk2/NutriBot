"""Nutrient scaling with hand-computed expectations."""

import uuid
from decimal import Decimal

import pytest

from app.core.exceptions import BusinessRuleError
from app.models import Food
from app.services.meal_service import ItemRequest, scale_nutrients


def food(**overrides: object) -> Food:
    values: dict[str, object] = {
        "id": uuid.uuid4(),
        "name": "Roti",
        "grams_per_serving": Decimal("40"),
        "calories": Decimal("297"),
        "protein_g": Decimal("9.5"),
        "carbohydrates_g": Decimal("56"),
        "fat_g": Decimal("3.7"),
        "fiber_g": Decimal("4.0"),
    }
    return Food(**{**values, **overrides})


def test_servings_use_the_foods_serving_weight() -> None:
    n = scale_nutrients(food(), ItemRequest(uuid.uuid4(), servings=2))  # 2 x 40 g = 80 g
    assert n.quantity_g == Decimal("80.00")
    assert n.calories == Decimal("237.60")
    assert n.protein_g == Decimal("7.60")
    assert n.carbohydrates_g == Decimal("44.80")
    assert n.fat_g == Decimal("2.96")
    assert n.fiber_g == Decimal("3.20")


def test_grams_scale_linearly_from_per_100g() -> None:
    n = scale_nutrients(food(), ItemRequest(uuid.uuid4(), quantity_g=150))
    assert n.calories == Decimal("445.50")
    assert n.protein_g == Decimal("14.25")


def test_missing_fibre_counts_as_zero() -> None:
    n = scale_nutrients(food(fiber_g=None), ItemRequest(uuid.uuid4(), quantity_g=100))
    assert n.fiber_g == Decimal("0.00")


def test_rounding_is_half_up_to_two_places() -> None:
    n = scale_nutrients(food(calories=Decimal("100.5")), ItemRequest(uuid.uuid4(), quantity_g=33))
    assert n.calories == Decimal("33.17")  # 33.165 -> half up


def test_absurd_quantities_are_refused() -> None:
    with pytest.raises(BusinessRuleError) as exc:
        scale_nutrients(food(), ItemRequest(uuid.uuid4(), servings=1000))  # 40 kg
    assert exc.value.code == "ITEM_QUANTITY_OUT_OF_RANGE"
