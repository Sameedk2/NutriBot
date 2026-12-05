import uuid
from datetime import date, datetime

from sqlalchemy import delete, func, select

from app.models import WeightEntry
from app.repositories.base import BaseRepository

MAX_TREND_ROWS = 5000


class WeightRepository(BaseRepository):
    """Every query is scoped by ``user_id``."""

    async def add(self, entry: WeightEntry) -> WeightEntry:
        self._session.add(entry)
        await self._session.flush()
        return entry

    async def get_for_user(self, entry_id: uuid.UUID, user_id: uuid.UUID) -> WeightEntry | None:
        result = await self._session.execute(
            select(WeightEntry).where(WeightEntry.id == entry_id, WeightEntry.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self, user_id: uuid.UUID, *, start: date, end: date, limit: int, offset: int
    ) -> tuple[list[WeightEntry], int]:
        conditions = [
            WeightEntry.user_id == user_id,
            WeightEntry.local_date >= start,
            WeightEntry.local_date <= end,
        ]
        total = (
            await self._session.execute(
                select(func.count()).select_from(WeightEntry).where(*conditions)
            )
        ).scalar_one()
        rows = await self._session.execute(
            select(WeightEntry)
            .where(*conditions)
            .order_by(WeightEntry.recorded_at.desc(), WeightEntry.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows.scalars().all()), int(total)

    async def in_range(self, user_id: uuid.UUID, *, start: date, end: date) -> list[WeightEntry]:
        """All entries in the window, oldest first (bounded)."""
        rows = await self._session.execute(
            select(WeightEntry)
            .where(
                WeightEntry.user_id == user_id,
                WeightEntry.local_date >= start,
                WeightEntry.local_date <= end,
            )
            .order_by(WeightEntry.recorded_at.asc(), WeightEntry.id.asc())
            .limit(MAX_TREND_ROWS)
        )
        return list(rows.scalars().all())

    async def latest_at_or_before(
        self, user_id: uuid.UUID, instant: datetime, *, exclude_id: uuid.UUID | None = None
    ) -> WeightEntry | None:
        statement = select(WeightEntry).where(
            WeightEntry.user_id == user_id, WeightEntry.recorded_at <= instant
        )
        if exclude_id is not None:
            statement = statement.where(WeightEntry.id != exclude_id)
        result = await self._session.execute(
            statement.order_by(WeightEntry.recorded_at.desc(), WeightEntry.id.asc()).limit(1)
        )
        return result.scalar_one_or_none()

    async def delete_for_user(self, entry_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        result = await self._session.execute(
            delete(WeightEntry)
            .where(WeightEntry.id == entry_id, WeightEntry.user_id == user_id)
            .returning(WeightEntry.id)
        )
        return result.first() is not None

    async def refresh(self, entry: WeightEntry) -> None:
        await self._session.refresh(entry)
