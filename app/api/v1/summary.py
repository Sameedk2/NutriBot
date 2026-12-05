from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import CurrentUser, SummaryServiceDep
from app.api.openapi import errors
from app.models.enums import MealType
from app.schemas.meal import Nutrients
from app.schemas.summary import DailySummary, MacroTargets, MealTypeTotals, WaterSummary
from app.services.summary_service import DaySummary

router = APIRouter(prefix="/summary", tags=["summary"])


def _percent(part: float, whole: float) -> float | None:
    return round(part / whole * 100, 1) if whole > 0 else None


def build_daily(s: DaySummary) -> DailySummary:
    t = {k: float(v) for k, v in s.totals.items()}
    totals = Nutrients(**t)
    targets: MacroTargets | None = None
    remaining: Nutrients | None = None
    water_target: int | None = None
    if s.profile is not None:
        p = s.profile
        targets = MacroTargets(
            calories=int(p.daily_calorie_target or 0),
            protein_g=float(p.daily_protein_target_g or 0),
            carbohydrates_g=float(p.daily_carbohydrate_target_g or 0),
            fat_g=float(p.daily_fat_target_g or 0),
            water_ml=int(p.water_target_ml or 0),
        )
        water_target = targets.water_ml
        remaining = Nutrients(
            calories=round(targets.calories - totals.calories, 2),
            protein_g=round(targets.protein_g - totals.protein_g, 2),
            carbohydrates_g=round(targets.carbohydrates_g - totals.carbohydrates_g, 2),
            fat_g=round(targets.fat_g - totals.fat_g, 2),
            fiber_g=0.0,  # there is no fibre target
        )
    by_type = {
        meal_type: MealTypeTotals(
            meal_count=agg.meal_count,
            calories=float(agg.calories),
            protein_g=float(agg.protein_g),
            carbohydrates_g=float(agg.carbohydrates_g),
            fat_g=float(agg.fat_g),
            fiber_g=float(agg.fiber_g),
        )
        for meal_type, agg in s.by_type.items()
    }
    return DailySummary(
        date=s.day,
        timezone=s.timezone,
        meal_count=s.meal_count,
        totals=totals,
        targets=targets,
        remaining=remaining,
        calorie_percent_of_target=_percent(totals.calories, targets.calories) if targets else None,
        by_meal_type={m: by_type[m] for m in MealType if m in by_type},
        water=WaterSummary(
            total_ml=s.water_ml,
            target_ml=water_target,
            remaining_ml=None if water_target is None else water_target - s.water_ml,
            percent_of_target=_percent(s.water_ml, water_target) if water_target else None,
        ),
    )


@router.get(
    "/daily",
    response_model=DailySummary,
    summary="Daily nutrition summary",
    description="Totals for one local day against the profile targets. Defaults to today.",
    responses=errors(401, 422),
)
async def daily_summary(
    user: CurrentUser,
    service: SummaryServiceDep,
    day: Annotated[date | None, Query(alias="date", description="Local day")] = None,
) -> DailySummary:
    return build_daily(await service.daily(user.id, day))
