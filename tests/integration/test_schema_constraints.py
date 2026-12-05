"""The database itself must reject bad data, regardless of what the application does."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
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
    CaloriesSource,
    FoodSource,
    Goal,
    Sex,
    TargetSource,
)
from tests import factories as f

pytestmark = pytest.mark.integration


async def violates(session: AsyncSession, constraint: str) -> None:
    """Flush pending changes and assert PostgreSQL rejects them via ``constraint``."""
    with pytest.raises(IntegrityError) as excinfo:
        await session.flush()
    assert constraint in str(excinfo.value)
    await session.rollback()


# ---------------------------------------------------------------- users & auth


async def test_user_defaults_are_set_by_the_database(session: AsyncSession) -> None:
    user = await f.create_user(session)
    await session.refresh(user)
    assert isinstance(user.id, uuid.UUID)
    assert user.is_active is True
    assert user.is_verified is False
    assert user.password_hash is None
    assert user.created_at is not None and user.updated_at is not None


async def test_duplicate_email_rejected(session: AsyncSession) -> None:
    await f.create_user(session, email="dup@example.test")
    session.add(User(email="dup@example.test"))
    await violates(session, "uq_users_email")


async def test_email_must_be_lowercase(session: AsyncSession) -> None:
    session.add(User(email="Mixed@Example.test"))
    await violates(session, "ck_users_email_lowercase")


async def test_same_google_account_cannot_link_to_two_users(session: AsyncSession) -> None:
    first, second = await f.create_user(session), await f.create_user(session)
    await f.create_oauth_identity(session, first, subject="g-123")
    session.add(OAuthIdentity(user_id=second.id, provider=AuthProvider.GOOGLE, subject="g-123"))
    await violates(session, "uq_oauth_identities_provider_subject")


async def test_user_cannot_link_two_google_accounts(session: AsyncSession) -> None:
    user = await f.create_user(session)
    await f.create_oauth_identity(session, user, subject="g-1")
    session.add(OAuthIdentity(user_id=user.id, provider=AuthProvider.GOOGLE, subject="g-2"))
    await violates(session, "uq_oauth_identities_user_id_provider")


async def test_refresh_token_hash_is_unique(session: AsyncSession) -> None:
    user = await f.create_user(session)
    await f.create_refresh_token(session, user, token_hash="a" * 64)
    session.add(
        RefreshToken(
            user_id=user.id,
            family_id=uuid.uuid4(),
            token_hash="a" * 64,
            expires_at=datetime(2027, 1, 1, tzinfo=UTC),
        )
    )
    await violates(session, "uq_refresh_tokens_token_hash")


async def test_foreign_keys_are_enforced(session: AsyncSession) -> None:
    session.add(
        WeightEntry(user_id=uuid.uuid4(), weight_kg=70, recorded_at=f.NOW, local_date=f.TODAY)
    )
    await violates(session, "fk_weight_entries_user_id_users")


# ---------------------------------------------------------------- profile


async def test_profile_defaults(session: AsyncSession) -> None:
    user = await f.create_user(session)
    profile = await f.create_profile(session, user)
    await session.refresh(profile)
    assert profile.target_source is TargetSource.CALCULATED
    assert profile.timezone == "UTC"
    assert profile.daily_calorie_target is None  # targets are computed later, not guessed


async def test_one_profile_per_user(session: AsyncSession) -> None:
    user = await f.create_user(session)
    await f.create_profile(session, user)
    session.add(
        NutritionProfile(
            user_id=user.id,
            date_of_birth=date(1990, 1, 1),
            sex=Sex.FEMALE,
            height_cm=160,
            weight_kg=60,
            activity_level=ActivityLevel.LIGHT,
            goal=Goal.MAINTENANCE,
        )
    )
    await violates(session, "uq_nutrition_profiles_user_id")


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"height_cm": Decimal("10")}, "ck_nutrition_profiles_height_plausible"),
        ({"weight_kg": Decimal("600")}, "ck_nutrition_profiles_weight_plausible"),
        ({"target_weight_kg": Decimal("5")}, "ck_nutrition_profiles_target_weight_plausible"),
        ({"daily_calorie_target": 0}, "ck_nutrition_profiles_calorie_target_range"),
        (
            {"daily_protein_target_g": Decimal("-1")},
            "ck_nutrition_profiles_macro_targets_non_negative",
        ),
        ({"water_target_ml": 0}, "ck_nutrition_profiles_water_target_range"),
    ],
)
async def test_profile_value_ranges(
    session: AsyncSession, overrides: dict[str, object], constraint: str
) -> None:
    user = await f.create_user(session)
    base: dict[str, Any] = {
        "user_id": user.id,
        "date_of_birth": date(1990, 1, 1),
        "sex": Sex.MALE,
        "height_cm": Decimal("170"),
        "weight_kg": Decimal("70"),
        "activity_level": ActivityLevel.LIGHT,
        "goal": Goal.MAINTENANCE,
    }
    session.add(NutritionProfile(**{**base, **overrides}))
    await violates(session, constraint)


async def test_enum_values_are_enforced_by_the_database_not_just_python(
    session: AsyncSession,
) -> None:
    user = await f.create_user(session)
    with pytest.raises(IntegrityError) as excinfo:
        await session.execute(
            text(
                "INSERT INTO nutrition_profiles "
                "(user_id, date_of_birth, sex, height_cm, weight_kg, activity_level, goal) "
                "VALUES (:u, '1990-01-01', 'robot', 170, 70, 'light', 'maintenance')"
            ),
            {"u": user.id},
        )
    assert "ck_nutrition_profiles_sex" in str(excinfo.value)


# ---------------------------------------------------------------- foods


async def test_food_check_constraints(session: AsyncSession) -> None:
    base: dict[str, Any] = {
        "name": "X",
        "source": FoodSource.SEED,
        "serving_size": 1,
        "serving_unit": "g",
        "grams_per_serving": 1,
        "calories": 100,
        "protein_g": 1,
        "carbohydrates_g": 1,
        "fat_g": 1,
    }
    cases: list[tuple[dict[str, Any], str]] = [
        ({"calories": -1}, "ck_foods_calories_range"),
        ({"protein_g": 101}, "ck_foods_macros_range"),
        ({"fiber_g": -0.5}, "ck_foods_micros_range"),
        ({"grams_per_serving": 0}, "ck_foods_serving_positive"),
    ]
    for overrides, constraint in cases:
        session.add(Food(**{**base, **overrides}))
        await violates(session, constraint)


async def test_food_source_and_external_id_unique_for_idempotent_imports(
    session: AsyncSession,
) -> None:
    await f.create_food(session, source=FoodSource.IMPORT, external_id="IFCT-A001")
    session.add(
        Food(
            name="Same again",
            source=FoodSource.IMPORT,
            external_id="IFCT-A001",
            serving_size=1,
            serving_unit="g",
            grams_per_serving=1,
            calories=1,
            protein_g=0,
            carbohydrates_g=0,
            fat_g=0,
        )
    )
    await violates(session, "uq_foods_source_external_id")


async def test_foods_without_external_id_can_repeat(session: AsyncSession) -> None:
    await f.create_food(session, name="Roti", external_id=None)
    await f.create_food(session, name="Roti", external_id=None)  # no violation


async def test_search_vector_is_generated_and_matches(session: AsyncSession) -> None:
    await f.create_food(session, name="Paneer Butter Masala", brand="Amul")
    await f.create_food(session, name="Moong Dal")
    found = (
        (
            await session.execute(
                select(Food.name).where(
                    Food.search_vector.op("@@")(text("to_tsquery('simple','paneer & amul')"))
                )
            )
        )
        .scalars()
        .all()
    )
    assert found == ["Paneer Butter Masala"]


async def test_trigram_similarity_tolerates_typos(session: AsyncSession) -> None:
    await f.create_food(session, name="Paneer")
    await f.create_food(session, name="Chicken breast")
    found = (
        (
            await session.execute(
                text("SELECT name FROM foods WHERE similarity(name, 'paner') > 0.3")
            )
        )
        .scalars()
        .all()
    )
    assert found == ["Paneer"]


# ---------------------------------------------------------------- meals


async def test_meal_item_quantity_and_nutrients_validated(session: AsyncSession) -> None:
    user = await f.create_user(session)
    meal = await f.create_meal(session, user)
    food = await f.create_food(session)
    base = {
        "meal_id": meal.id,
        "food_id": food.id,
        "food_name": food.name,
        "quantity_g": 100,
        "calories": 1,
        "protein_g": 0,
        "carbohydrates_g": 0,
        "fat_g": 0,
    }
    session.add(MealItem(**{**base, "quantity_g": 0}))
    await violates(session, "ck_meal_items_quantity_range")
    session.add(MealItem(**{**base, "calories": -5}))
    await violates(session, "ck_meal_items_nutrients_non_negative")


async def test_invalid_meal_type_rejected_by_database(session: AsyncSession) -> None:
    user = await f.create_user(session)
    with pytest.raises(IntegrityError) as excinfo:
        await session.execute(
            text(
                "INSERT INTO meals (user_id, meal_type, eaten_at, local_date) "
                "VALUES (:u, 'brunch', now(), current_date)"
            ),
            {"u": user.id},
        )
    assert "ck_meals_meal_type" in str(excinfo.value)


async def test_logged_food_cannot_be_hard_deleted(session: AsyncSession) -> None:
    user = await f.create_user(session)
    meal = await f.create_meal(session, user)
    food = await f.create_food(session)
    await f.create_meal_item(session, meal, food)
    await session.execute(text("DELETE FROM foods WHERE id = :id"), {"id": food.id})
    with pytest.raises(IntegrityError) as excinfo:  # deferred FK: enforced at commit time
        await session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert "fk_meal_items_food_id_foods" in str(excinfo.value)


# ---------------------------------------------------------------- weight / water / exercise


async def test_weight_and_water_ranges(session: AsyncSession) -> None:
    user_id = (await f.create_user(session)).id  # rollback() expires ORM objects; keep the id
    session.add(
        WeightEntry(user_id=user_id, weight_kg=Decimal("5"), recorded_at=f.NOW, local_date=f.TODAY)
    )
    await violates(session, "ck_weight_entries_weight_plausible")
    session.add(WaterEntry(user_id=user_id, amount_ml=0, consumed_at=f.NOW, local_date=f.TODAY))
    await violates(session, "ck_water_entries_amount_range")


async def test_exercise_calories_must_declare_their_source(session: AsyncSession) -> None:
    user = await f.create_user(session)
    base = {
        "user_id": user.id,
        "name": "Run",
        "duration_min": 20,
        "performed_at": f.NOW,
        "local_date": f.TODAY,
    }
    session.add(ExerciseEntry(**{**base, "calories_burned": Decimal("200")}))
    await violates(session, "ck_exercise_entries_calories_source_matches_value")
    session.add(ExerciseEntry(**{**base, "calories_source": CaloriesSource.ESTIMATED}))
    await violates(session, "ck_exercise_entries_calories_source_matches_value")

    await session.refresh(user)  # rollback() expired it
    ok = await f.create_exercise(
        session, user, calories_burned=Decimal("210.5"), calories_source=CaloriesSource.ESTIMATED
    )
    assert ok.calories_source is CaloriesSource.ESTIMATED
    await f.create_exercise(session, user)  # neither value nor source: fine


async def test_exercise_duration_validated(session: AsyncSession) -> None:
    user = await f.create_user(session)
    session.add(
        ExerciseEntry(
            user_id=user.id, name="x", duration_min=0, performed_at=f.NOW, local_date=f.TODAY
        )
    )
    await violates(session, "ck_exercise_entries_duration_range")


async def test_meals_are_queryable_by_user_and_day(session: AsyncSession) -> None:
    alice, bob = await f.create_user(session), await f.create_user(session)
    await f.create_meal(session, alice)
    await f.create_meal(session, bob)
    mine = (await session.execute(select(Meal).where(Meal.user_id == alice.id))).scalars().all()
    assert len(mine) == 1 and mine[0].user_id == alice.id
