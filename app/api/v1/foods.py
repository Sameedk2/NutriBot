"""Food catalogue endpoints: global foods plus the caller's own custom foods."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies import CurrentUser, FoodServiceDep
from app.api.openapi import errors
from app.models import Food
from app.repositories.food_repository import Scope
from app.schemas.food import FoodCreateRequest, FoodList, FoodRead, FoodUpdateRequest
from app.services.food_service import FoodData

router = APIRouter(prefix="/foods", tags=["foods"])


def _read(food: Food, user_id: uuid.UUID) -> FoodRead:
    model = FoodRead.model_validate(food)
    return model.model_copy(update={"is_custom": food.owner_id == user_id})


@router.get("", response_model=FoodList, summary="Search foods", responses=errors(401, 422))
async def list_foods(
    user: CurrentUser,
    service: FoodServiceDep,
    q: Annotated[
        str | None, Query(max_length=100, description="Words in the name or brand")
    ] = None,
    scope: Annotated[Scope, Query(description="all, global (catalogue) or mine")] = "all",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> FoodList:
    page = await service.search(user.id, query=q, scope=scope, limit=limit, offset=offset)
    return FoodList(
        items=[_read(f, user.id) for f in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=FoodRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom food (nutrients per 100 g)",
    responses=errors(401, 409, 422),
)
async def create_food(
    body: FoodCreateRequest, user: CurrentUser, service: FoodServiceDep
) -> FoodRead:
    food = await service.create(user.id, FoodData(**body.model_dump()))
    return _read(food, user.id)


@router.get("/{food_id}", response_model=FoodRead, summary="Get a food", responses=errors(401, 404))
async def get_food(food_id: uuid.UUID, user: CurrentUser, service: FoodServiceDep) -> FoodRead:
    return _read(await service.get(user.id, food_id), user.id)


@router.patch(
    "/{food_id}",
    response_model=FoodRead,
    summary="Update one of my custom foods",
    responses=errors(401, 403, 404, 422),
)
async def update_food(
    food_id: uuid.UUID, body: FoodUpdateRequest, user: CurrentUser, service: FoodServiceDep
) -> FoodRead:
    changes = body.model_dump(exclude_unset=True)
    return _read(await service.update(user.id, food_id, changes), user.id)


@router.delete(
    "/{food_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Archive one of my custom foods",
    description="Past meals keep their recorded nutrients; the food stops appearing in search.",
    responses=errors(401, 403, 404),
)
async def archive_food(food_id: uuid.UUID, user: CurrentUser, service: FoodServiceDep) -> Response:
    await service.archive(user.id, food_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
