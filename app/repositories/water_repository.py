import uuid
from datetime import date

from sqlalchemy import delete, func, select

from app.models import WaterEntry
from app.repositories.base import BaseRepository


class WaterRepository(BaseRepository):
    async def add(self, entry: WaterEntry) -> WaterEntry:
        self._session.add(entry)
        await self._session.flush()
        return entry

    async def list_for_day(self, user_id: uuid.UUID, day: date) -> list[WaterEntry]:
        rows = await self._session.execute(
            select(WaterEntry)
            .where(WaterEntry.user_id == user_id, WaterEntry.local_date == day)
            .order_by(WaterEntry.consumed_at.asc(), WaterEntry.id.asc())
        )
        return list(rows.scalars().all())

    async def total_for_day(self, user_id: uuid.UUID, day: date) -> int:
        result = await self._session.execute(
            select(func.coalesce(func.sum(WaterEntry.amount_ml), 0)).where(
                WaterEntry.user_id == user_id, WaterEntry.local_date == day
            )
        )
        return int(result.scalar_one())

    async def totals_by_day(self, user_id: uuid.UUID, *, start: date, end: date) -> dict[date, int]:
        rows = await self._session.execute(
            select(WaterEntry.local_date, func.sum(WaterEntry.amount_ml))
            .where(
                WaterEntry.user_id == user_id,
                WaterEntry.local_date >= start,
                WaterEntry.local_date <= end,
            )
            .group_by(WaterEntry.local_date)
        )
        return {row[0]: int(row[1]) for row in rows.all()}

    async def delete_for_user(self, entry_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Returns whether a row of *this user's* was removed."""
        result = await self._session.execute(
            delete(WaterEntry)
            .where(WaterEntry.id == entry_id, WaterEntry.user_id == user_id)
            .returning(WaterEntry.id)
        )
        return result.first() is not None

    async def refresh(self, entry: WaterEntry) -> None:
        await self._session.refresh(entry)
