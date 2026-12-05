import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import MealType
from app.models.food import Food
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, enum_type


class Meal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A meal. Totals are *not* stored: they are always aggregated from ``meal_items``."""

    __tablename__ = "meals"
    __table_args__ = (Index("ix_meals_user_id_local_date", "user_id", "local_date"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    meal_type: Mapped[MealType] = mapped_column(enum_type(MealType, "meal_type"), nullable=False)
    eaten_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # The user's calendar day (profile timezone) at eaten_at; powers fast daily summaries.
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500))

    items: Mapped[list["MealItem"]] = relationship(
        back_populates="meal", cascade="all, delete-orphan", passive_deletes=True, lazy="raise"
    )


class MealItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One food in a meal, with nutrients **snapshotted** at log time (computed server-side)."""

    __tablename__ = "meal_items"
    __table_args__ = (
        CheckConstraint("quantity_g > 0 AND quantity_g <= 20000", name="quantity_range"),
        CheckConstraint(
            "calories >= 0 AND protein_g >= 0 AND carbohydrates_g >= 0 "
            "AND fat_g >= 0 AND fiber_g >= 0",
            name="nutrients_non_negative",
        ),
        Index("ix_meal_items_meal_id", "meal_id"),
        Index("ix_meal_items_food_id", "food_id"),
    )

    meal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meals.id", ondelete="CASCADE"), nullable=False
    )
    # A food that is still logged cannot be hard-deleted. The check is DEFERRED to commit so
    # that deleting a user can cascade through both their private foods and their meal items
    # in whatever order PostgreSQL fires the cascades (an immediate check fails depending on it).
    food_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("foods.id", deferrable=True, initially="DEFERRED"), nullable=False
    )
    food_name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity_g: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)

    calories: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    protein_g: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    carbohydrates_g: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    fat_g: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    fiber_g: Mapped[Decimal] = mapped_column(
        Numeric(7, 2), nullable=False, server_default=text("0")
    )

    meal: Mapped[Meal] = relationship(back_populates="items", lazy="raise")
    food: Mapped[Food] = relationship(lazy="raise")
