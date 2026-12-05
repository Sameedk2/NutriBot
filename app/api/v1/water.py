import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies import CurrentUser, WaterServiceDep
from app.api.openapi import errors
from app.models import WaterEntry
from app.schemas.water import WaterCreateRequest, WaterDayRead, WaterEntryRead

router = APIRouter(prefix="/water", tags=["water"])


def _entry(entry: WaterEntry) -> WaterEntryRead:
    return WaterEntryRead(
        id=entry.id,
        amount_ml=entry.amount_ml,
        consumed_at=entry.consumed_at,
        local_date=entry.local_date,
    )


@router.post(
    "",
    response_model=WaterEntryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Log water intake",
    responses=errors(401, 422),
)
async def add_water(
    body: WaterCreateRequest, user: CurrentUser, service: WaterServiceDep
) -> WaterEntryRead:
    return _entry(await service.add(user.id, body.amount_ml, body.consumed_at))


@router.get(
    "",
    response_model=WaterDayRead,
    summary="Water logged on a day (default today, in your timezone)",
    responses=errors(401, 422),
)
async def water_for_day(
    user: CurrentUser,
    service: WaterServiceDep,
    day: Annotated[date | None, Query(alias="date", description="Local day")] = None,
) -> WaterDayRead:
    resolved, entries, target = await service.day(user.id, day)
    return WaterDayRead(
        date=resolved,
        total_ml=sum(e.amount_ml for e in entries),
        target_ml=target,
        entries=[_entry(e) for e in entries],
    )


@router.delete(
    "/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a water entry",
    responses=errors(401, 404),
)
async def delete_water(
    entry_id: uuid.UUID, user: CurrentUser, service: WaterServiceDep
) -> Response:
    await service.delete(user.id, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
