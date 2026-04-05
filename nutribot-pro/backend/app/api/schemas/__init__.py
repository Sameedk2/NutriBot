"""Pydantic schemas for request/response validation."""
from app.api.schemas.user import UserCreateSchema, UserResponseSchema, UserLoginSchema, UserGoalsSchema
from app.api.schemas.nutrition import (
    FoodLogCreateSchema, 
    WaterLogCreateSchema, 
    ExerciseLogCreateSchema,
    NutritionLogResponseSchema,
    DailyStatsSchema,
    WeeklyStatsSchema
)
from app.api.schemas.chat import ChatMessageSchema, ChatResponseSchema, IntentSchema

__all__ = [
    "UserCreateSchema",
    "UserResponseSchema", 
    "UserLoginSchema",
    "UserGoalsSchema",
    "FoodLogCreateSchema",
    "WaterLogCreateSchema",
    "ExerciseLogCreateSchema",
    "NutritionLogResponseSchema",
    "DailyStatsSchema",
    "WeeklyStatsSchema",
    "ChatMessageSchema",
    "ChatResponseSchema",
    "IntentSchema",
]
