import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.models import Meal, MealItem
from app.models.enums import MealType
from app.repositories.base import BaseRepository


@dataclass(frozen=True, slots=True)
class MealPage:
    meals: list[Meal]
    total: int


@dataclass(frozen=True, slots=True)
class DayAggregate:
    day: date
    meal_count: int
    calories: Decimal
    protein_g: Decimal
    carbohydrates_g: Decimal
    fat_g: Decimal


@dataclass(frozen=True, slots=True)
class MealTypeAggregate:
    meal_type: MealType
    meal_count: int
    calories: Decimal
    protein_g: Decimal
    carbohydrates_g: Decimal
    fat_g: Decimal
    fiber_g: Decimal


class MealRepository(BaseRepository):
    """Every query is scoped by ``user_id``; a meal id alone never selects a row."""

    async def add(self, meal: Meal) -> Meal:
        self._session.add(meal)
        await self._session.flush()
        return meal

    async def get_for_user(self, meal_id: uuid.UUID, user_id: uuid.UUID) -> Meal | None:
        result = await self._session.execute(
            select(Meal)
            .where(Meal.id == meal_id, Meal.user_id == user_id)
            .options(selectinload(Meal.items))
        )
        return result.scalar_one_or_none()

    async def reload(self, meal_id: uuid.UUID, user_id: uuid.UUID) -> Meal | None:
        """Re-read a meal and its items from the database, replacing any stale in-memory state."""
        result = await self._session.execute(
            select(Meal)
            .where(Meal.id == meal_id, Meal.user_id == user_id)
            .options(selectinload(Meal.items))
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        start: date,
        end: date,
        limit: int,
        offset: int,
    ) -> MealPage:
        conditions = [Meal.user_id == user_id, Meal.local_date >= start, Meal.local_date <= end]
        total = (
            await self._session.execute(select(func.count()).select_from(Meal).where(*conditions))
        ).scalar_one()
        rows = await self._session.execute(
            select(Meal)
            .where(*conditions)
            .options(selectinload(Meal.items))
            .order_by(Meal.eaten_at.desc(), Meal.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return MealPage(meals=list(rows.scalars().all()), total=int(total))

    async def delete(self, meal: Meal) -> None:
        await self._session.execute(
            delete(Meal).where(Meal.id == meal.id, Meal.user_id == meal.user_id)
        )

    async def totals_by_type(self, user_id: uuid.UUID, day: date) -> list[MealTypeAggregate]:
        """One aggregate row per meal type that has items on ``day``."""
        rows = await self._session.execute(
            select(
                Meal.meal_type,
                func.count(func.distinct(Meal.id)),
                func.coalesce(func.sum(MealItem.calories), 0),
                func.coalesce(func.sum(MealItem.protein_g), 0),
                func.coalesce(func.sum(MealItem.carbohydrates_g), 0),
                func.coalesce(func.sum(MealItem.fat_g), 0),
                func.coalesce(func.sum(MealItem.fiber_g), 0),
            )
            .join(MealItem, MealItem.meal_id == Meal.id)
            .where(Meal.user_id == user_id, Meal.local_date == day)
            .group_by(Meal.meal_type)
        )
        return [
            MealTypeAggregate(
                meal_type=row[0],
                meal_count=int(row[1]),
                calories=Decimal(row[2]),
                protein_g=Decimal(row[3]),
                carbohydrates_g=Decimal(row[4]),
                fat_g=Decimal(row[5]),
                fiber_g=Decimal(row[6]),
            )
            for row in rows.all()
        ]

    async def totals_by_day(
        self, user_id: uuid.UUID, *, start: date, end: date
    ) -> dict[date, DayAggregate]:
        """One aggregate per local day that has logged items in ``[start, end]``."""
        rows = await self._session.execute(
            select(
                Meal.local_date,
                func.count(func.distinct(Meal.id)),
                func.coalesce(func.sum(MealItem.calories), 0),
                func.coalesce(func.sum(MealItem.protein_g), 0),
                func.coalesce(func.sum(MealItem.carbohydrates_g), 0),
                func.coalesce(func.sum(MealItem.fat_g), 0),
            )
            .join(MealItem, MealItem.meal_id == Meal.id)
            .where(Meal.user_id == user_id, Meal.local_date >= start, Meal.local_date <= end)
            .group_by(Meal.local_date)
        )
        return {
            row[0]: DayAggregate(
                day=row[0],
                meal_count=int(row[1]),
                calories=Decimal(row[2]),
                protein_g=Decimal(row[3]),
                carbohydrates_g=Decimal(row[4]),
                fat_g=Decimal(row[5]),
            )
            for row in rows.all()
        }

    async def refresh(self, meal: Meal) -> None:
        await self._session.refresh(meal)
