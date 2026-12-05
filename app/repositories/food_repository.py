import uuid
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import ColumnElement, func, or_, select

from app.models import Food
from app.repositories.base import BaseRepository

Scope = Literal["all", "global", "mine"]
_SIMILARITY_THRESHOLD = 0.4
_MIN_FUZZY_LENGTH = 4  # shorter words are too ambiguous to fuzz


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@dataclass(frozen=True, slots=True)
class FoodPage:
    items: list[Food]
    total: int


class FoodRepository(BaseRepository):
    """Foods are visible to a user when they are global (``owner_id`` NULL) or the user's own.

    Every method takes the acting ``user_id`` so the visibility rule cannot be forgotten.
    """

    @staticmethod
    def _visible(user_id: uuid.UUID) -> ColumnElement[bool]:
        return or_(Food.owner_id.is_(None), Food.owner_id == user_id)

    async def get_visible(self, food_id: uuid.UUID, user_id: uuid.UUID) -> Food | None:
        """A food the user may read. Archived foods stay readable by id so history keeps working."""
        result = await self._session.execute(
            select(Food).where(Food.id == food_id, self._visible(user_id))
        )
        return result.scalar_one_or_none()

    async def get_available_many(
        self, food_ids: list[uuid.UUID], user_id: uuid.UUID
    ) -> dict[uuid.UUID, Food]:
        """Foods the user may log right now: visible to them and not archived."""
        if not food_ids:
            return {}
        result = await self._session.execute(
            select(Food).where(
                Food.id.in_(food_ids), self._visible(user_id), Food.is_archived.is_(False)
            )
        )
        return {f.id: f for f in result.scalars().all()}

    async def get_owned(self, food_id: uuid.UUID, user_id: uuid.UUID) -> Food | None:
        result = await self._session.execute(
            select(Food).where(Food.id == food_id, Food.owner_id == user_id)
        )
        return result.scalar_one_or_none()

    async def count_owned(self, user_id: uuid.UUID) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(Food).where(Food.owner_id == user_id)
        )
        return int(result.scalar_one())

    async def add(self, food: Food) -> Food:
        self._session.add(food)
        await self._session.flush()
        return food

    async def refresh(self, food: Food) -> None:
        await self._session.refresh(food)

    async def search(
        self,
        user_id: uuid.UUID,
        *,
        query: str | None,
        scope: Scope,
        limit: int,
        offset: int,
    ) -> FoodPage:
        conditions: list[ColumnElement[bool]] = [
            self._visible(user_id),
            Food.is_archived.is_(False),
        ]
        if scope == "global":
            conditions.append(Food.owner_id.is_(None))
        elif scope == "mine":
            conditions.append(Food.owner_id == user_id)

        text = " ".join((query or "").split()).lower()
        page = await self._run(conditions, text, fuzzy=False, limit=limit, offset=offset)
        if page.total == 0 and len(text.split(" ")) == 1 and len(text) >= _MIN_FUZZY_LENGTH:
            # Nothing matched literally: fall back to typo-tolerant matching ("panner" -> paneer).
            page = await self._run(conditions, text, fuzzy=True, limit=limit, offset=offset)
        return page

    async def _run(
        self,
        base: list[ColumnElement[bool]],
        text: str,
        *,
        fuzzy: bool,
        limit: int,
        offset: int,
    ) -> FoodPage:
        conditions = list(base)
        order: list[ColumnElement[Any]] = [Food.name.asc(), Food.id.asc()]
        if text:
            if fuzzy:
                similarity = func.word_similarity(text, func.lower(Food.name))
                conditions.append(similarity >= _SIMILARITY_THRESHOLD)
                # strict_word_similarity breaks ties: whole-word matches beat partial ones.
                strict = func.strict_word_similarity(text, func.lower(Food.name))
                order = [strict.desc(), similarity.desc(), Food.name.asc(), Food.id.asc()]
            else:
                # Every word must appear in the name or brand (substring match, served by the
                # trigram index). Exact name first, then names starting with the query.
                for token in text.split(" "):
                    pattern = f"%{_escape_like(token)}%"
                    conditions.append(
                        or_(
                            Food.name.ilike(pattern, escape="\\"),
                            Food.brand.ilike(pattern, escape="\\"),
                        )
                    )
                order = [
                    (func.lower(Food.name) == text).desc(),
                    Food.name.ilike(f"{_escape_like(text)}%", escape="\\").desc(),
                    Food.name.asc(),
                    Food.id.asc(),
                ]

        total_result = await self._session.execute(
            select(func.count()).select_from(Food).where(*conditions)
        )
        rows = await self._session.execute(
            select(Food).where(*conditions).order_by(*order).limit(limit).offset(offset)
        )
        return FoodPage(items=list(rows.scalars().all()), total=int(total_result.scalar_one()))
