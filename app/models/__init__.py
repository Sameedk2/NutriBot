"""Importing this package registers every model on ``Base.metadata`` (needed by Alembic)."""

from app.models.auth import EmailToken, OAuthIdentity, RefreshToken
from app.models.exercise import ExerciseEntry
from app.models.food import Food
from app.models.meal import Meal, MealItem
from app.models.profile import NutritionProfile
from app.models.user import User
from app.models.water import WaterEntry
from app.models.weight import WeightEntry

__all__ = [
    "EmailToken",
    "ExerciseEntry",
    "Food",
    "Meal",
    "MealItem",
    "NutritionProfile",
    "OAuthIdentity",
    "RefreshToken",
    "User",
    "WaterEntry",
    "WeightEntry",
]
