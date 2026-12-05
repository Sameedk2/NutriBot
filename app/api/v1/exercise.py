"""Exercise tracking endpoints. Always scoped to the authenticated user."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies import CurrentUser, ExerciseServiceDep
from app.api.openapi import errors
from app.models import ExerciseEntry
from app.schemas.exercise import (
    ActivityRead,
    ExerciseCreateRequest,
    ExerciseList,
    ExerciseRead,
    ExerciseTotals,
    ExerciseUpdateRequest,
)
from app.services.exercise_math import ACTIVITIES

router = APIRouter(prefix="/exercise", tags=["exercise"])


def _read(entry: ExerciseEntry) -> ExerciseRead:
    return ExerciseRead(
        id=entry.id,
        name=entry.name,
        activity=entry.activity,
        duration_min=entry.duration_min,
        sets=entry.sets,
        reps=entry.reps,
        weight_kg=None if entry.weight_kg is None else float(entry.weight_kg),
        calories_burned=None if entry.calories_burned is None else float(entry.calories_burned),
        calories_source=entry.calories_source,
        performed_at=entry.performed_at,
        local_date=entry.local_date,
    )


@router.get(
    "/activities",
    response_model=list[ActivityRead],
    summary="Activities that calories can be estimated for",
    responses=errors(401),
)
async def list_activities(user: CurrentUser) -> list[ActivityRead]:
    return [ActivityRead(key=a.key, label=a.label, met=a.met) for a in ACTIVITIES.values()]


@router.post(
    "",
    response_model=ExerciseRead,
    status_code=status.HTTP_201_CREATED,
    summary="Log exercise",
    description=(
        "Give `calories_burned` to record your own figure (`calories_source: user_entered`), or an "
        "`activity` to have calories estimated from your body weight (`estimated`)."
    ),
    responses=errors(401, 422),
)
async def log_exercise(
    body: ExerciseCreateRequest, user: CurrentUser, service: ExerciseServiceDep
) -> ExerciseRead:
    entry = await service.create(user.id, **body.model_dump())
    return _read(entry)


@router.get(
    "",
    response_model=ExerciseList,
    summary="List exercise for a day or date range (default: today)",
    responses=errors(401, 422),
)
async def list_exercise(
    user: CurrentUser,
    service: ExerciseServiceDep,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> ExerciseList:
    listing = await service.list_entries(
        user.id, start=start_date, end=end_date, limit=limit, offset=offset
    )
    a = listing.aggregate
    return ExerciseList(
        items=[_read(e) for e in listing.entries],
        total=listing.total,
        limit=limit,
        offset=offset,
        totals=ExerciseTotals(
            entries=a.entries,
            duration_min=a.duration_min,
            calories_burned=float(a.calories_estimated + a.calories_user_entered),
            calories_estimated=float(a.calories_estimated),
            calories_user_entered=float(a.calories_user_entered),
            entries_without_calories=a.entries_without_calories,
        ),
    )


@router.get(
    "/{entry_id}", response_model=ExerciseRead, summary="Get an entry", responses=errors(401, 404)
)
async def get_exercise(
    entry_id: uuid.UUID, user: CurrentUser, service: ExerciseServiceDep
) -> ExerciseRead:
    return _read(await service.get(user.id, entry_id))


@router.patch(
    "/{entry_id}",
    response_model=ExerciseRead,
    summary="Update an entry",
    responses=errors(401, 404, 422),
)
async def update_exercise(
    entry_id: uuid.UUID, body: ExerciseUpdateRequest, user: CurrentUser, service: ExerciseServiceDep
) -> ExerciseRead:
    entry = await service.update(user.id, entry_id, body.model_dump(exclude_unset=True))
    return _read(entry)


@router.delete(
    "/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an entry",
    responses=errors(401, 404),
)
async def delete_exercise(
    entry_id: uuid.UUID, user: CurrentUser, service: ExerciseServiceDep
) -> Response:
    await service.delete(user.id, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
