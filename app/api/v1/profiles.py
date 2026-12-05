"""Nutrition profile endpoints. The profile always belongs to the authenticated user."""

from fastapi import APIRouter, Response, status

from app.api.dependencies import CurrentUser, ProfileServiceDep
from app.api.openapi import errors
from app.schemas.profile import (
    AdvisoryRead,
    ManualTargetsInput,
    ProfileFields,
    ProfilePatchRequest,
    ProfileRead,
    ProfileUpsertRequest,
    RecommendationRead,
    StoredTargets,
    TargetValues,
)
from app.services.calorie_service import ManualTargets, Recommendation
from app.services.profile_service import ProfileChanges, ProfileData, ProfileView

router = APIRouter(prefix="/profile", tags=["profile"])


def _manual(value: ManualTargetsInput | None) -> ManualTargets | None:
    if value is None:
        return None
    return ManualTargets(
        calories=value.calories,
        protein_g=value.protein_g,
        carbohydrates_g=value.carbohydrates_g,
        fat_g=value.fat_g,
        water_ml=value.water_ml,
    )


def _recommendation_read(rec: Recommendation) -> RecommendationRead:
    t = rec.targets
    return RecommendationRead(
        age=rec.age,
        bmi=rec.bmi,
        bmr=rec.bmr,
        tdee=rec.tdee,
        targets=TargetValues(
            calories=t.calories,
            protein_g=t.protein_g,
            carbohydrates_g=t.carbohydrates_g,
            fat_g=t.fat_g,
            water_ml=t.water_ml,
        ),
        advisories=[AdvisoryRead(code=a.code, message=a.message) for a in rec.advisories],
    )


def _profile_read(view: ProfileView) -> ProfileRead:
    p = view.profile
    rec = view.recommendation
    return ProfileRead(
        date_of_birth=p.date_of_birth,
        age=rec.age,
        sex=p.sex,
        height_cm=float(p.height_cm),
        weight_kg=float(p.weight_kg),
        bmi=rec.bmi,
        activity_level=p.activity_level,
        goal=p.goal,
        target_weight_kg=float(p.target_weight_kg) if p.target_weight_kg is not None else None,
        timezone=p.timezone,
        targets=StoredTargets(
            calories=int(p.daily_calorie_target or 0),
            protein_g=float(p.daily_protein_target_g or 0),
            carbohydrates_g=float(p.daily_carbohydrate_target_g or 0),
            fat_g=float(p.daily_fat_target_g or 0),
            water_ml=int(p.water_target_ml or 0),
            source=p.target_source,
        ),
        recommendation=_recommendation_read(rec),
        advisories=[AdvisoryRead(code=a.code, message=a.message) for a in view.advisories],
        updated_at=p.updated_at,
    )


@router.get("", response_model=ProfileRead, summary="Get my profile", responses=errors(401, 404))
async def get_profile(user: CurrentUser, service: ProfileServiceDep) -> ProfileRead:
    return _profile_read(await service.get(user.id))


@router.put(
    "",
    response_model=ProfileRead,
    summary="Create or replace my profile",
    description="Targets are calculated server-side unless `manual_targets` is supplied.",
    responses={201: {"model": ProfileRead, "description": "Profile created"}, **errors(401, 422)},
)
async def put_profile(
    body: ProfileUpsertRequest,
    response: Response,
    user: CurrentUser,
    service: ProfileServiceDep,
) -> ProfileRead:
    view = await service.upsert(
        user.id,
        ProfileData(
            date_of_birth=body.date_of_birth,
            sex=body.sex,
            height_cm=body.height_cm,
            weight_kg=body.weight_kg,
            activity_level=body.activity_level,
            goal=body.goal,
            target_weight_kg=body.target_weight_kg,
            timezone=body.timezone,
            manual_targets=_manual(body.manual_targets),
        ),
    )
    if view.created:
        response.status_code = status.HTTP_201_CREATED
    return _profile_read(view)


@router.patch(
    "",
    response_model=ProfileRead,
    summary="Update part of my profile",
    responses=errors(401, 404, 422),
)
async def patch_profile(
    body: ProfilePatchRequest, user: CurrentUser, service: ProfileServiceDep
) -> ProfileRead:
    sent = body.model_fields_set
    view = await service.patch(
        user.id,
        ProfileChanges(
            date_of_birth=body.date_of_birth,
            sex=body.sex,
            height_cm=body.height_cm,
            weight_kg=body.weight_kg,
            activity_level=body.activity_level,
            goal=body.goal,
            target_weight_kg=body.target_weight_kg,
            clear_target_weight="target_weight_kg" in sent and body.target_weight_kg is None,
            timezone=body.timezone,
            manual_targets=_manual(body.manual_targets),
            clear_manual_targets="manual_targets" in sent and body.manual_targets is None,
        ),
    )
    return _profile_read(view)


@router.post(
    "/recommend-targets",
    response_model=RecommendationRead,
    summary="Preview calculated targets (nothing is saved)",
    responses=errors(401, 422),
)
async def recommend_targets(
    body: ProfileFields, user: CurrentUser, service: ProfileServiceDep
) -> RecommendationRead:
    rec = service.recommend(
        ProfileData(
            date_of_birth=body.date_of_birth,
            sex=body.sex,
            height_cm=body.height_cm,
            weight_kg=body.weight_kg,
            activity_level=body.activity_level,
            goal=body.goal,
            target_weight_kg=body.target_weight_kg,
            timezone=body.timezone,
        )
    )
    return _recommendation_read(rec)


@router.post(
    "/apply-recommended-targets",
    response_model=ProfileRead,
    summary="Discard manual targets and use calculated ones",
    responses=errors(401, 404, 422),
)
async def apply_recommended(user: CurrentUser, service: ProfileServiceDep) -> ProfileRead:
    return _profile_read(await service.apply_recommended(user.id))
