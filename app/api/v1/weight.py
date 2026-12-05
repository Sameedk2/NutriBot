"""Weight tracking endpoints. Always scoped to the authenticated user."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies import CurrentUser, WeightServiceDep
from app.api.openapi import errors
from app.models import WeightEntry
from app.schemas.weight import (
    WeightCreateRequest,
    WeightEntryRead,
    WeightList,
    WeightPoint,
    WeightTrend,
    WeightUpdateRequest,
)
from app.services.weight_service import MAX_TREND_DAYS, MIN_TREND_DAYS, TrendResult

router = APIRouter(prefix="/weight", tags=["weight"])


def _read(entry: WeightEntry, advisories: list[str] | None = None) -> WeightEntryRead:
    return WeightEntryRead(
        id=entry.id,
        weight_kg=float(entry.weight_kg),
        recorded_at=entry.recorded_at,
        local_date=entry.local_date,
        advisories=advisories or [],
    )


def trend_to_read(result: TrendResult) -> WeightTrend:
    latest = result.latest
    return WeightTrend(
        days=result.days,
        start_date=result.start,
        end_date=result.end,
        points=[
            WeightPoint(date=p.day, weight_kg=p.weight_kg, trend_kg=p.trend_kg)
            for p in result.points
        ],
        latest_weight_kg=latest.weight_kg if latest else None,
        latest_trend_kg=latest.trend_kg if latest else None,
        change_kg=result.change_kg,
        weekly_rate_kg=result.weekly_rate_kg,
        target_weight_kg=result.target_weight_kg,
        remaining_to_target_kg=result.remaining_to_target_kg,
        progress_percent=result.progress_percent,
        profile_weight_kg=result.profile_weight_kg,
        profile_weight_out_of_date=result.profile_weight_out_of_date,
    )


@router.post(
    "",
    response_model=WeightEntryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Log a weight reading",
    description=(
        "Does not change the weight in your profile (which drives calorie targets); "
        "see `profile_weight_out_of_date` on the trend endpoint."
    ),
    responses=errors(401, 422),
)
async def log_weight(
    body: WeightCreateRequest, user: CurrentUser, service: WeightServiceDep
) -> WeightEntryRead:
    saved = await service.log(user.id, body.weight_kg, body.recorded_at)
    return _read(saved.entry, saved.advisories)


@router.get(
    "",
    response_model=WeightList,
    summary="List weight readings (default: last 30 days)",
    responses=errors(401, 422),
)
async def list_weight(
    user: CurrentUser,
    service: WeightServiceDep,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> WeightList:
    entries, total = await service.list_entries(
        user.id, start=start_date, end=end_date, limit=limit, offset=offset
    )
    return WeightList(items=[_read(e) for e in entries], total=total, limit=limit, offset=offset)


@router.get(
    "/trend",
    response_model=WeightTrend,
    summary="Weight trend over the last N days",
    description=(
        "One point per day (latest reading), an exponentially smoothed trend, change, weekly rate "
        "and progress towards the target weight in your profile."
    ),
    responses=errors(401, 422),
)
async def weight_trend(
    user: CurrentUser,
    service: WeightServiceDep,
    days: Annotated[int, Query(ge=MIN_TREND_DAYS, le=MAX_TREND_DAYS)] = 30,
) -> WeightTrend:
    return trend_to_read(await service.trend(user.id, days))


@router.get(
    "/{entry_id}",
    response_model=WeightEntryRead,
    summary="Get a reading",
    responses=errors(401, 404),
)
async def get_weight(
    entry_id: uuid.UUID, user: CurrentUser, service: WeightServiceDep
) -> WeightEntryRead:
    return _read(await service.get(user.id, entry_id))


@router.patch(
    "/{entry_id}",
    response_model=WeightEntryRead,
    summary="Correct a reading",
    responses=errors(401, 404, 422),
)
async def update_weight(
    entry_id: uuid.UUID, body: WeightUpdateRequest, user: CurrentUser, service: WeightServiceDep
) -> WeightEntryRead:
    saved = await service.update(user.id, entry_id, body.model_dump(exclude_unset=True))
    return _read(saved.entry, saved.advisories)


@router.delete(
    "/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a reading",
    responses=errors(401, 404),
)
async def delete_weight(
    entry_id: uuid.UUID, user: CurrentUser, service: WeightServiceDep
) -> Response:
    await service.delete(user.id, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
