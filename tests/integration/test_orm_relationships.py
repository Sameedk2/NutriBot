import pytest
from sqlalchemy import select
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Meal, MealItem, User
from app.models.enums import MealType
from tests import factories as f

pytestmark = pytest.mark.integration


async def test_meal_with_items_persists_through_relationships(session: AsyncSession) -> None:
    user = await f.create_user(session)
    food = await f.create_food(session)
    meal = Meal(user_id=user.id, meal_type=MealType.DINNER, eaten_at=f.NOW, local_date=f.TODAY)
    meal.items = [
        MealItem(
            food_id=food.id,
            food_name=food.name,
            quantity_g=150,
            calories=397,
            protein_g=27,
            carbohydrates_g=2,
            fat_g=31,
        ),
        MealItem(
            food_id=food.id,
            food_name=food.name,
            quantity_g=50,
            calories=132,
            protein_g=9,
            carbohydrates_g=1,
            fat_g=10,
        ),
    ]
    session.add(meal)
    await session.commit()
    meal_id = meal.id
    session.expunge_all()

    loaded = (
        await session.execute(
            select(Meal).where(Meal.id == meal_id).options(selectinload(Meal.items))
        )
    ).scalar_one()
    assert len(loaded.items) == 2


async def test_unloaded_relationships_fail_loudly_instead_of_lazy_loading(
    session: AsyncSession,
) -> None:
    user = await f.create_user(session)
    await f.create_profile(session, user)
    user_id = user.id
    session.expunge_all()

    fetched = (await session.execute(select(User).where(User.id == user_id))).scalar_one()
    with pytest.raises(InvalidRequestError):  # lazy="raise": no silent N+1 / async IO surprises
        _ = fetched.profile

    with_profile = (
        await session.execute(
            select(User).where(User.id == user_id).options(selectinload(User.profile))
        )
    ).scalar_one()
    assert with_profile.profile is not None
    assert with_profile.profile.user_id == user_id


async def test_user_repr_never_leaks_password_hash(session: AsyncSession) -> None:
    user = await f.create_user(session, password_hash="$argon2id$secret-material")
    assert "argon2" not in repr(user)
    assert "secret-material" not in repr(user)
