"""Nutrition log models with polymorphic inheritance for different log types."""
from datetime import datetime, date
from typing import TYPE_CHECKING, Optional

from sqlalchemy import String, DateTime, Date, Float, Integer, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db

if TYPE_CHECKING:
    from app.models.user import User


class NutritionLog(db.Model):
    """Base class for all nutrition logs (food, water, exercise)."""
    
    __tablename__ = "nutrition_logs"
    
    # Polymorphic identity column
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    
    # Primary key
    id: Mapped[int] = mapped_column(primary_key=True)
    
    # Foreign key to user
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Common fields
    log_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        default=date.today,
        index=True
    )
    
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    
    # Calories (positive for food, negative for exercise)
    calories: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
    
    # Polymorphic configuration
    __mapper_args__ = {
        "polymorphic_identity": "nutrition_log",
        "polymorphic_on": "type",
    }
    
    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="nutrition_logs")
    
    # Indexes for performance
    __table_args__ = (
        Index('ix_nutrition_logs_user_date', 'user_id', 'log_date'),
        Index('ix_nutrition_logs_user_type_date', 'user_id', 'type', 'log_date'),
    )
    
    def to_dict(self) -> dict:
        """Serialize log to dictionary."""
        return {
            "id": self.id,
            "type": self.type,
            "user_id": self.user_id,
            "log_date": self.log_date.isoformat() if self.log_date else None,
            "name": self.name,
            "calories": self.calories,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
    
    def __repr__(self) -> str:
        return f"<NutritionLog(id={self.id}, type={self.type}, name={self.name})>"


class FoodLog(NutritionLog):
    """Food entry with macronutrient breakdown."""
    
    __mapper_args__ = {
        "polymorphic_identity": "food",
    }
    
    # Macronutrients (in grams)
    protein_g: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=0)
    carbs_g: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=0)
    fat_g: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=0)
    
    # Serving information
    serving_size: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    serving_unit: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    # Meal category
    meal_type: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        default="snack"
    )  # breakfast, lunch, dinner, snack
    
    def to_dict(self) -> dict:
        """Serialize food log to dictionary."""
        base = super().to_dict()
        base.update({
            "protein_g": self.protein_g,
            "carbs_g": self.carbs_g,
            "fat_g": self.fat_g,
            "serving_size": self.serving_size,
            "serving_unit": self.serving_unit,
            "meal_type": self.meal_type,
        })
        return base


class WaterLog(NutritionLog):
    """Water intake entry."""
    
    __mapper_args__ = {
        "polymorphic_identity": "water",
    }
    
    # Amount in milliliters
    amount_ml: Mapped[int] = mapped_column(Integer, nullable=False, default=250)
    
    def __init__(self, **kwargs):
        """Override init to set default name and zero calories."""
        kwargs.setdefault("name", "Water")
        kwargs.setdefault("calories", 0)
        super().__init__(**kwargs)
    
    def to_dict(self) -> dict:
        """Serialize water log to dictionary."""
        base = super().to_dict()
        base.update({
            "amount_ml": self.amount_ml,
        })
        return base


class ExerciseLog(NutritionLog):
    """Exercise entry with calories burned."""
    
    __mapper_args__ = {
        "polymorphic_identity": "exercise",
    }
    
    # Duration in minutes
    duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Exercise type
    exercise_type: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        default="cardio"
    )  # cardio, strength, flexibility, sport
    
    # Intensity level
    intensity: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        default="moderate"
    )  # low, moderate, high
    
    def __init__(self, **kwargs):
        """Override init to ensure calories are negative (burned)."""
        calories = kwargs.get("calories", 0)
        if calories and calories > 0:
            kwargs["calories"] = -calories
        super().__init__(**kwargs)
    
    def to_dict(self) -> dict:
        """Serialize exercise log to dictionary."""
        base = super().to_dict()
        base.update({
            "duration_minutes": self.duration_minutes,
            "exercise_type": self.exercise_type,
            "intensity": self.intensity,
        })
        return base
