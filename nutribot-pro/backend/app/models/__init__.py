"""SQLAlchemy 2.0 models with type hints and proper relationships."""
from app.models.user import User
from app.models.nutrition_log import NutritionLog, FoodLog, WaterLog, ExerciseLog
from app.models.chat_history import ChatHistory

__all__ = [
    "User",
    "NutritionLog", 
    "FoodLog",
    "WaterLog",
    "ExerciseLog",
    "ChatHistory",
]
