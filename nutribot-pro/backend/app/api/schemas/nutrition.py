"""Nutrition log Pydantic schemas."""
from datetime import date, datetime
from typing import Optional, List

from pydantic import BaseModel, Field, field_validator


class FoodLogCreateSchema(BaseModel):
    """Schema for creating a food log entry."""
    name: str = Field(min_length=1, max_length=200)
    calories: float = Field(ge=0, le=50000)
    protein_g: Optional[float] = Field(default=0, ge=0, le=1000)
    carbs_g: Optional[float] = Field(default=0, ge=0, le=2000)
    fat_g: Optional[float] = Field(default=0, ge=0, le=1000)
    serving_size: Optional[float] = Field(default=None, ge=0)
    serving_unit: Optional[str] = Field(default=None, max_length=50)
    meal_type: str = Field(default="snack", pattern="^(breakfast|lunch|dinner|snack)$")
    log_date: Optional[date] = Field(default=None)
    
    @field_validator("log_date", mode="before")
    @classmethod
    def set_default_date(cls, v):
        return v or date.today()


class WaterLogCreateSchema(BaseModel):
    """Schema for creating a water log entry."""
    amount_ml: int = Field(ge=50, le=5000, default=250)
    log_date: Optional[date] = Field(default=None)
    
    @field_validator("log_date", mode="before")
    @classmethod
    def set_default_date(cls, v):
        return v or date.today()


class ExerciseLogCreateSchema(BaseModel):
    """Schema for creating an exercise log entry."""
    name: str = Field(min_length=1, max_length=200)
    calories: float = Field(ge=0, le=50000)  # Calories burned (stored as negative)
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    exercise_type: str = Field(default="cardio", pattern="^(cardio|strength|flexibility|sport)$")
    intensity: str = Field(default="moderate", pattern="^(low|moderate|high)$")
    log_date: Optional[date] = Field(default=None)
    
    @field_validator("log_date", mode="before")
    @classmethod
    def set_default_date(cls, v):
        return v or date.today()


class NutritionLogResponseSchema(BaseModel):
    """Schema for nutrition log response."""
    id: int
    type: str
    user_id: int
    log_date: date
    name: str
    calories: Optional[float]
    # Food-specific fields
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    serving_size: Optional[float] = None
    serving_unit: Optional[str] = None
    meal_type: Optional[str] = None
    # Water-specific fields
    amount_ml: Optional[int] = None
    # Exercise-specific fields
    duration_minutes: Optional[int] = None
    exercise_type: Optional[str] = None
    intensity: Optional[str] = None
    # Timestamps
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class MacroStatsSchema(BaseModel):
    """Macro nutrient statistics."""
    protein_g: float
    carbs_g: float
    fat_g: float
    protein_goal: float
    carbs_goal: float
    fat_goal: float
    protein_percentage: float
    carbs_percentage: float
    fat_percentage: float


class DailyStatsSchema(BaseModel):
    """Daily nutrition statistics."""
    date: date
    calories_consumed: float
    calories_burned: float
    calories_goal: float
    calories_remaining: float
    water_ml: int
    water_goal_ml: int
    water_percentage: float
    macros: MacroStatsSchema
    food_entries: int
    exercise_entries: int


class WeeklyDaySchema(BaseModel):
    """Single day in weekly stats."""
    date: date
    calories_consumed: float
    calories_burned: float
    water_ml: int
    is_goal_met: bool


class WeeklyStatsSchema(BaseModel):
    """Weekly nutrition statistics."""
    start_date: date
    end_date: date
    days: List[WeeklyDaySchema]
    avg_calories_consumed: float
    avg_calories_burned: float
    total_water_ml: int
    goal_met_days: int
    goal_percentage: float


class LogQueryParams(BaseModel):
    """Query parameters for fetching logs."""
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    log_type: Optional[str] = Field(default=None, pattern="^(food|water|exercise)$")
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)
