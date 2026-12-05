"""Deleting a user must remove everything they own and nothing that belongs to anyone else."""

import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.models import (
    EmailToken,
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
from app.models.enums import EmailTokenPurpose
from tests import factories as f

pytestmark = pytest.mark.integration

USER_OWNED = (
    NutritionProfile,
    OAuthIdentity,
    RefreshToken,
    EmailToken,
    Meal,
    WaterEntry,
    WeightEntry,
    ExerciseEntry,
)


async def populate(session: AsyncSession, user: User, shared_food: Food) -> Food:
    """Give ``user`` one row of everything, including a private food they have logged."""
    await f.create_profile(session, user)
    await f.create_oauth_identity(session, user)
    await f.create_refresh_token(session, user)
    session.add(
        EmailToken(
            user_id=user.id,
            purpose=EmailTokenPurpose.VERIFY_EMAIL,
            token_hash=f"{user.id}".replace("-", "") * 2,
            expires_at=datetime(2027, 1, 1, tzinfo=UTC),
        )
    )
    await session.commit()
    await f.create_water(session, user)
    await f.create_weight(session, user)
    await f.create_exercise(session, user)

    private_food = await f.create_food(session, name="Grandma's khichdi", owner_id=user.id)
    meal = await f.create_meal(session, user)
    await f.create_meal_item(session, meal, private_food)
    await f.create_meal_item(session, meal, shared_food)
    return private_food


async def count(session: AsyncSession, model: type, **where: object) -> int:
    stmt = select(func.count()).select_from(model)
    for column, value in where.items():
        stmt = stmt.where(getattr(model, column) == value)
    return int((await session.execute(stmt)).scalar_one())


async def test_deleting_a_user_cascades_to_everything_they_own(session: AsyncSession) -> None:
    alice, bob = await f.create_user(session), await f.create_user(session)
    global_food = await f.create_food(session, name="Basmati rice")
    alice_private = await populate(session, alice, global_food)
    await populate(session, bob, global_food)

    # Core DELETE => exercises the database's ON DELETE rules, not the ORM's.
    await session.execute(delete(User).where(User.id == alice.id))
    # Deferred constraints normally fire at COMMIT; force them now (the test txn never commits).
    await session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))

    for model in USER_OWNED:
        assert await count(session, model, user_id=alice.id) == 0, model.__name__
    assert await count(session, Food, id=alice_private.id) == 0  # their private food went too
    assert await count(session, MealItem) == 2  # only Bob's two items remain

    # Bob and the global catalogue are untouched.
    assert await count(session, User, id=bob.id) == 1
    for model in USER_OWNED:
        assert await count(session, model, user_id=bob.id) >= 1, model.__name__
    assert await count(session, Food, id=global_food.id) == 1


async def test_deleting_a_meal_removes_its_items_but_not_the_foods(session: AsyncSession) -> None:
    user = await f.create_user(session)
    food = await f.create_food(session)
    meal = await f.create_meal(session, user)
    await f.create_meal_item(session, meal, food)

    await session.execute(delete(Meal).where(Meal.id == meal.id))

    assert await count(session, MealItem) == 0
    assert await count(session, Food, id=food.id) == 1


async def test_updated_at_changes_on_update_and_created_at_does_not(engine: AsyncEngine) -> None:
    """Needs real commits (now() is frozen inside one transaction); cleans up after itself."""
    async with AsyncSession(engine, expire_on_commit=False) as db:
        user = User(email=f"ts-{uuid.uuid4().hex[:8]}@example.test")
        db.add(user)
        await db.commit()
        created, first_updated = user.created_at, user.updated_at
        try:
            await asyncio.sleep(0.05)
            user.full_name = "Changed"
            await db.commit()
            await db.refresh(user)
            assert user.created_at == created
            assert user.updated_at > first_updated
        finally:
            await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
            await db.commit()
