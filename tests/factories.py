"""Small helpers that build valid rows; tests override only what they care about."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ExerciseEntry,
    Food,
    Meal,
    MealItem,
    NutritionProfile,
    OAuthIdentity,
    RefreshToken,
    User,
    WaterEntry,
    WeightEntry,
)
from app.models.enums import (
    ActivityLevel,
    AuthProvider,
    FoodSource,
    Goal,
    MealType,
    Sex,
)

NOW = datetime(2026, 10, 2, 8, 30, tzinfo=UTC)
TODAY = date(2026, 10, 2)


async def _save[T](session: AsyncSession, obj: T) -> T:
    session.add(obj)
    await session.commit()  # releases the test SAVEPOINT; outer transaction still rolls back
    return obj


async def create_user(session: AsyncSession, **overrides: Any) -> User:
    values: dict[str, Any] = {"email": f"user-{uuid.uuid4().hex[:10]}@example.test"}
    return await _save(session, User(**{**values, **overrides}))


async def create_profile(session: AsyncSession, user: User, **overrides: Any) -> NutritionProfile:
    values: dict[str, Any] = {
        "user_id": user.id,
        "date_of_birth": date(1995, 5, 17),
        "sex": Sex.MALE,
        "height_cm": Decimal("175.0"),
        "weight_kg": Decimal("78.50"),
        "activity_level": ActivityLevel.MODERATE,
        "goal": Goal.FAT_LOSS,
    }
    return await _save(session, NutritionProfile(**{**values, **overrides}))


async def create_food(session: AsyncSession, **overrides: Any) -> Food:
    values: dict[str, Any] = {
        "name": "Paneer",
        "source": FoodSource.SEED,
        "serving_size": Decimal("100"),
        "serving_unit": "g",
        "grams_per_serving": Decimal("100"),
        "calories": Decimal("265"),
        "protein_g": Decimal("18.3"),
        "carbohydrates_g": Decimal("1.2"),
        "fat_g": Decimal("20.8"),
    }
    return await _save(session, Food(**{**values, **overrides}))


async def create_meal(session: AsyncSession, user: User, **overrides: Any) -> Meal:
    values: dict[str, Any] = {
        "user_id": user.id,
        "meal_type": MealType.DINNER,
        "eaten_at": NOW,
        "local_date": TODAY,
    }
    return await _save(session, Meal(**{**values, **overrides}))


async def create_meal_item(
    session: AsyncSession, meal: Meal, food: Food, **overrides: Any
) -> MealItem:
    values: dict[str, Any] = {
        "meal_id": meal.id,
        "food_id": food.id,
        "food_name": food.name,
        "quantity_g": Decimal("150"),
        "calories": Decimal("397.5"),
        "protein_g": Decimal("27.45"),
        "carbohydrates_g": Decimal("1.8"),
        "fat_g": Decimal("31.2"),
    }
    return await _save(session, MealItem(**{**values, **overrides}))


async def create_weight(session: AsyncSession, user: User, **overrides: Any) -> WeightEntry:
    values: dict[str, Any] = {
        "user_id": user.id,
        "weight_kg": Decimal("78.40"),
        "recorded_at": NOW,
        "local_date": TODAY,
    }
    return await _save(session, WeightEntry(**{**values, **overrides}))


async def create_water(session: AsyncSession, user: User, **overrides: Any) -> WaterEntry:
    values: dict[str, Any] = {
        "user_id": user.id,
        "amount_ml": 250,
        "consumed_at": NOW,
        "local_date": TODAY,
    }
    return await _save(session, WaterEntry(**{**values, **overrides}))


async def create_exercise(session: AsyncSession, user: User, **overrides: Any) -> ExerciseEntry:
    values: dict[str, Any] = {
        "user_id": user.id,
        "name": "Bench press",
        "duration_min": 30,
        "performed_at": NOW,
        "local_date": TODAY,
    }
    return await _save(session, ExerciseEntry(**{**values, **overrides}))


async def create_oauth_identity(
    session: AsyncSession, user: User, **overrides: Any
) -> OAuthIdentity:
    values: dict[str, Any] = {
        "user_id": user.id,
        "provider": AuthProvider.GOOGLE,
        "subject": f"google-{uuid.uuid4().hex}",
    }
    return await _save(session, OAuthIdentity(**{**values, **overrides}))


async def create_refresh_token(session: AsyncSession, user: User, **overrides: Any) -> RefreshToken:
    values: dict[str, Any] = {
        "user_id": user.id,
        "family_id": uuid.uuid4(),
        "token_hash": uuid.uuid4().hex + uuid.uuid4().hex,
        "expires_at": datetime(2026, 11, 1, tzinfo=UTC),
    }
    return await _save(session, RefreshToken(**{**values, **overrides}))
