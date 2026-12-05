"""One endpoint that feeds a home screen: today, exercise, weight trend and the last week."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import CurrentUser, DashboardServiceDep
from app.api.openapi import errors
from app.api.v1.summary import build_daily
from app.api.v1.weight import trend_to_read
from app.schemas.dashboard import (
    Dashboard,
    DashboardProfile,
    WeekAverages,
    WeekDay,
    WeekView,
)
from app.schemas.exercise import ExerciseTotals
from app.services.dashboard_service import MAX_WEEK_DAYS, MIN_WEEK_DAYS, DashboardData
from app.services.weight_service import MAX_TREND_DAYS, MIN_TREND_DAYS

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def build_dashboard(data: DashboardData) -> Dashboard:
    today = build_daily(data.summary)
    a = data.exercise_today
    profile = data.summary.profile
    week = data.week
    return Dashboard(
        date=data.summary.day,
        timezone=data.summary.timezone,
        profile=DashboardProfile(
            has_profile=profile is not None,
            goal=profile.goal if profile else None,
            target_source=profile.target_source if profile else None,
            targets=today.targets,
        ),
        today=today,
        exercise_today=ExerciseTotals(
            entries=a.entries,
            duration_min=a.duration_min,
            calories_burned=float(a.calories_estimated + a.calories_user_entered),
            calories_estimated=float(a.calories_estimated),
            calories_user_entered=float(a.calories_user_entered),
            entries_without_calories=a.entries_without_calories,
        ),
        net_calories=data.net_calories,
        weight=trend_to_read(data.weight),
        week=WeekView(
            days=week.days,
            start_date=week.start,
            end_date=week.end,
            daily=[
                WeekDay(
                    date=d.day,
                    meal_count=d.meals.meal_count if d.meals else 0,
                    calories=float(d.meals.calories) if d.meals else 0.0,
                    protein_g=float(d.meals.protein_g) if d.meals else 0.0,
                    carbohydrates_g=float(d.meals.carbohydrates_g) if d.meals else 0.0,
                    fat_g=float(d.meals.fat_g) if d.meals else 0.0,
                    water_ml=d.water_ml,
                    exercise_calories_burned=float(d.exercise_kcal),
                )
                for d in week.daily
            ],
            days_logged=week.days_logged,
            averages=WeekAverages(
                calories=week.avg_calories,
                protein_g=week.avg_protein_g,
                water_ml=week.avg_water_ml,
                exercise_calories_burned=week.avg_exercise_kcal,
            ),
            days_on_target=week.on_target,
            logging_streak_days=week.streak,
        ),
    )


@router.get(
    "",
    response_model=Dashboard,
    summary="Home-screen dashboard",
    description=(
        "Everything a home screen needs in one call: the nutrition summary and water for a day "
        "(default today, in your timezone), exercise totals, the weight trend, and a week view "
        "with averages, on-target days and your logging streak."
    ),
    responses=errors(401, 422),
)
async def get_dashboard(
    user: CurrentUser,
    service: DashboardServiceDep,
    day: Annotated[date | None, Query(alias="date", description="Local day; default today")] = None,
    week_days: Annotated[int, Query(ge=MIN_WEEK_DAYS, le=MAX_WEEK_DAYS)] = 7,
    weight_days: Annotated[int, Query(ge=MIN_TREND_DAYS, le=MAX_TREND_DAYS)] = 30,
) -> Dashboard:
    data = await service.build(user.id, day, week_days=week_days, weight_days=weight_days)
    return build_dashboard(data)
