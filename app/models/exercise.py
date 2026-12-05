import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.enums import CaloriesSource
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, enum_type


class ExerciseEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "exercise_entries"
    __table_args__ = (
        CheckConstraint("duration_min BETWEEN 1 AND 1440", name="duration_range"),
        CheckConstraint("sets IS NULL OR sets BETWEEN 1 AND 1000", name="sets_range"),
        CheckConstraint("reps IS NULL OR reps BETWEEN 1 AND 10000", name="reps_range"),
        CheckConstraint("weight_kg IS NULL OR weight_kg BETWEEN 0 AND 1000", name="weight_range"),
        CheckConstraint(
            "calories_burned IS NULL OR calories_burned BETWEEN 0 AND 20000",
            name="calories_range",
        ),
        # A calorie figure must always say where it came from (and vice versa).
        CheckConstraint(
            "(calories_burned IS NULL) = (calories_source IS NULL)",
            name="calories_source_matches_value",
        ),
        Index("ix_exercise_entries_user_id_local_date", "user_id", "local_date"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # Key into the MET table (e.g. 'running_10kmh'); lets an estimate be recomputed after edits.
    activity: Mapped[str | None] = mapped_column(String(40))
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    sets: Mapped[int | None] = mapped_column(Integer)
    reps: Mapped[int | None] = mapped_column(Integer)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    calories_burned: Mapped[Decimal | None] = mapped_column(Numeric(7, 1))
    calories_source: Mapped[CaloriesSource | None] = mapped_column(
        enum_type(CaloriesSource, "calories_source")
    )
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
