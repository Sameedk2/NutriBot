import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class WeightEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "weight_entries"
    __table_args__ = (
        CheckConstraint("weight_kg BETWEEN 20 AND 500", name="weight_plausible"),
        Index("ix_weight_entries_user_id_recorded_at", "user_id", "recorded_at"),
        Index("ix_weight_entries_user_id_local_date", "user_id", "local_date"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
