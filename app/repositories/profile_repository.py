import uuid

from sqlalchemy import select

from app.models import NutritionProfile
from app.repositories.base import BaseRepository


class ProfileRepository(BaseRepository):
    """Every query is scoped by ``user_id``: there is no way to fetch someone else's profile."""

    async def get_by_user_id(self, user_id: uuid.UUID) -> NutritionProfile | None:
        result = await self._session.execute(
            select(NutritionProfile).where(NutritionProfile.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def add(self, profile: NutritionProfile) -> NutritionProfile:
        self._session.add(profile)
        await self._session.flush()
        return profile

    async def refresh(self, profile: NutritionProfile) -> None:
        """Reload server-generated columns (``updated_at``) that a commit leaves expired."""
        await self._session.refresh(profile)
