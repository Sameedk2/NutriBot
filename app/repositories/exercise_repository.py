import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select

from app.models import ExerciseEntry
from app.models.enums import CaloriesSource
from app.repositories.base import BaseRepository


@dataclass(frozen=True, slots=True)
class ExerciseAggregate:
    entries: int
    duration_min: int
    calories_estimated: Decimal
    calories_user_entered: Decimal
    entries_without_calories: int


class ExerciseRepository(BaseRepository):
    """Every query is scoped by ``user_id``."""

    async def add(self, entry: ExerciseEntry) -> ExerciseEntry:
        self._session.add(entry)
        await self._session.flush()
        return entry

    async def get_for_user(self, entry_id: uuid.UUID, user_id: uuid.UUID) -> ExerciseEntry | None:
        result = await self._session.execute(
            select(ExerciseEntry).where(
                ExerciseEntry.id == entry_id, ExerciseEntry.user_id == user_id
            )
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self, user_id: uuid.UUID, *, start: date, end: date, limit: int, offset: int
    ) -> tuple[list[ExerciseEntry], int]:
        conditions = [
            ExerciseEntry.user_id == user_id,
            ExerciseEntry.local_date >= start,
            ExerciseEntry.local_date <= end,
        ]
        total = (
            await self._session.execute(
                select(func.count()).select_from(ExerciseEntry).where(*conditions)
            )
        ).scalar_one()
        rows = await self._session.execute(
            select(ExerciseEntry)
            .where(*conditions)
            .order_by(ExerciseEntry.performed_at.desc(), ExerciseEntry.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows.scalars().all()), int(total)

    async def aggregate(self, user_id: uuid.UUID, *, start: date, end: date) -> ExerciseAggregate:
        """Totals over the whole range, keeping estimated and entered calories apart."""
        estimated = func.coalesce(
            func.sum(ExerciseEntry.calories_burned).filter(
                ExerciseEntry.calories_source == CaloriesSource.ESTIMATED
            ),
            0,
        )
        entered = func.coalesce(
            func.sum(ExerciseEntry.calories_burned).filter(
                ExerciseEntry.calories_source == CaloriesSource.USER_ENTERED
            ),
            0,
        )
        row = (
            await self._session.execute(
                select(
                    func.count(),
                    func.coalesce(func.sum(ExerciseEntry.duration_min), 0),
                    estimated,
                    entered,
                    func.count().filter(ExerciseEntry.calories_burned.is_(None)),
                ).where(
                    ExerciseEntry.user_id == user_id,
                    ExerciseEntry.local_date >= start,
                    ExerciseEntry.local_date <= end,
                )
            )
        ).one()
        return ExerciseAggregate(
            entries=int(row[0]),
            duration_min=int(row[1]),
            calories_estimated=Decimal(row[2] or 0),
            calories_user_entered=Decimal(row[3] or 0),
            entries_without_calories=int(row[4]),
        )

    async def calories_by_day(
        self, user_id: uuid.UUID, *, start: date, end: date
    ) -> dict[date, Decimal]:
        """Estimated + entered calories per local day (entries without calories add nothing)."""
        rows = await self._session.execute(
            select(
                ExerciseEntry.local_date,
                func.coalesce(func.sum(ExerciseEntry.calories_burned), 0),
            )
            .where(
                ExerciseEntry.user_id == user_id,
                ExerciseEntry.local_date >= start,
                ExerciseEntry.local_date <= end,
            )
            .group_by(ExerciseEntry.local_date)
        )
        return {row[0]: Decimal(row[1] or 0) for row in rows.all()}

    async def delete_for_user(self, entry_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        result = await self._session.execute(
            delete(ExerciseEntry)
            .where(ExerciseEntry.id == entry_id, ExerciseEntry.user_id == user_id)
            .returning(ExerciseEntry.id)
        )
        return result.first() is not None

    async def refresh(self, entry: ExerciseEntry) -> None:
        await self._session.refresh(entry)
