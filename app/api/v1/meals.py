"""Meal logging endpoints. Always scoped to the authenticated user."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Protocol

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies import CurrentUser, MealServiceDep
from app.api.openapi import errors
from app.models import Meal
from app.schemas.meal import (
    MealCreateRequest,
    MealItemInput,
    MealItemRead,
    MealList,
    MealRead,
    MealUpdateRequest,
    Nutrients,
)
from app.services.meal_service import ItemRequest, sum_items

router = APIRouter(prefix="/meals", tags=["meals"])


class _HasNutrients(Protocol):
    @property
    def calories(self) -> Decimal: ...
    @property
    def protein_g(self) -> Decimal: ...
    @property
    def carbohydrates_g(self) -> Decimal: ...
    @property
    def fat_g(self) -> Decimal: ...
    @property
    def fiber_g(self) -> Decimal: ...


def _nutrients(source: _HasNutrients) -> Nutrients:
    return Nutrients(
        calories=float(source.calories),
        protein_g=float(source.protein_g),
        carbohydrates_g=float(source.carbohydrates_g),
        fat_g=float(source.fat_g),
        fiber_g=float(source.fiber_g),
    )


def meal_to_read(meal: Meal) -> MealRead:
    items = [
        MealItemRead(
            id=i.id,
            food_id=i.food_id,
            food_name=i.food_name,
            quantity_g=float(i.quantity_g),
            **_nutrients(i).model_dump(),
        )
        for i in sorted(meal.items, key=lambda i: (i.created_at, i.id))
    ]
    return MealRead(
        id=meal.id,
        meal_type=meal.meal_type,
        eaten_at=meal.eaten_at,
        local_date=meal.local_date,
        notes=meal.notes,
        items=items,
        totals=_nutrients(sum_items(list(meal.items))),
        created_at=meal.created_at,
        updated_at=meal.updated_at,
    )


def _requests(body_items: list[MealItemInput]) -> list[ItemRequest]:
    return [ItemRequest(i.food_id, i.quantity_g, i.servings) for i in body_items]


@router.post(
    "",
    response_model=MealRead,
    status_code=status.HTTP_201_CREATED,
    summary="Log a meal",
    description="Send food ids and amounts only; nutrient values are calculated by the server.",
    responses=errors(401, 422),
)
async def create_meal(
    body: MealCreateRequest, user: CurrentUser, service: MealServiceDep
) -> MealRead:
    meal = await service.create(
        user.id,
        meal_type=body.meal_type,
        eaten_at=body.eaten_at,
        notes=body.notes,
        items=_requests(body.items),
    )
    return meal_to_read(meal)


@router.get(
    "",
    response_model=MealList,
    summary="List my meals for a day or a date range",
    description="Days are in your profile timezone. With no dates, returns today.",
    responses=errors(401, 422),
)
async def list_meals(
    user: CurrentUser,
    service: MealServiceDep,
    start_date: Annotated[date | None, Query(description="First local day (inclusive)")] = None,
    end_date: Annotated[date | None, Query(description="Last local day (inclusive)")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> MealList:
    meals, total, _, _ = await service.list_meals(
        user.id, start=start_date, end=end_date, limit=limit, offset=offset
    )
    return MealList(items=[meal_to_read(m) for m in meals], total=total, limit=limit, offset=offset)


@router.get("/{meal_id}", response_model=MealRead, summary="Get a meal", responses=errors(401, 404))
async def get_meal(meal_id: uuid.UUID, user: CurrentUser, service: MealServiceDep) -> MealRead:
    return meal_to_read(await service.get(user.id, meal_id))


@router.patch(
    "/{meal_id}",
    response_model=MealRead,
    summary="Update a meal",
    description="Sending `items` replaces all items and recalculates their nutrients.",
    responses=errors(401, 404, 422),
)
async def update_meal(
    meal_id: uuid.UUID, body: MealUpdateRequest, user: CurrentUser, service: MealServiceDep
) -> MealRead:
    changes = body.model_dump(exclude_unset=True, exclude={"items"})
    if body.items is not None:
        changes["items"] = _requests(body.items)
    return meal_to_read(await service.update(user.id, meal_id, changes))


@router.delete(
    "/{meal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a meal",
    responses=errors(401, 404),
)
async def delete_meal(meal_id: uuid.UUID, user: CurrentUser, service: MealServiceDep) -> Response:
    await service.delete(user.id, meal_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
