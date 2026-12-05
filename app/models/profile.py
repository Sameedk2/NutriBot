import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import ActivityLevel, Goal, Sex, TargetSource
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, enum_type
from app.models.user import User


class NutritionProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Body metrics, goal and daily targets. All units are metric."""

    __tablename__ = "nutrition_profiles"
    __table_args__ = (
        UniqueConstraint("user_id"),  # exactly one profile per user
        CheckConstraint("height_cm BETWEEN 50 AND 272", name="height_plausible"),
        CheckConstraint("weight_kg BETWEEN 20 AND 500", name="weight_plausible"),
        CheckConstraint(
            "target_weight_kg IS NULL OR target_weight_kg BETWEEN 20 AND 500",
            name="target_weight_plausible",
        ),
        CheckConstraint(
            "daily_calorie_target IS NULL OR daily_calorie_target BETWEEN 1 AND 20000",
            name="calorie_target_range",
        ),
        CheckConstraint(
            "(daily_protein_target_g IS NULL OR daily_protein_target_g >= 0) AND "
            "(daily_carbohydrate_target_g IS NULL OR daily_carbohydrate_target_g >= 0) AND "
            "(daily_fat_target_g IS NULL OR daily_fat_target_g >= 0)",
            name="macro_targets_non_negative",
        ),
        CheckConstraint(
            "water_target_ml IS NULL OR water_target_ml BETWEEN 1 AND 20000",
            name="water_target_range",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    sex: Mapped[Sex] = mapped_column(enum_type(Sex, "sex"), nullable=False)
    height_cm: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    activity_level: Mapped[ActivityLevel] = mapped_column(
        enum_type(ActivityLevel, "activity_level"), nullable=False
    )
    goal: Mapped[Goal] = mapped_column(enum_type(Goal, "goal"), nullable=False)
    target_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    daily_calorie_target: Mapped[int | None] = mapped_column(Integer)
    daily_protein_target_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    daily_carbohydrate_target_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    daily_fat_target_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    water_target_ml: Mapped[int | None] = mapped_column(Integer)
    # Whether the targets above came from our calculator or were set by the user.
    target_source: Mapped[TargetSource] = mapped_column(
        enum_type(TargetSource, "target_source"),
        nullable=False,
        server_default=TargetSource.CALCULATED.value,
    )
    # IANA name; used to turn timestamps into the user's local "day".
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="UTC")

    user: Mapped[User] = relationship(back_populates="profile", lazy="raise")
