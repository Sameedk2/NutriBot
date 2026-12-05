import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class WaterEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "water_entries"
    __table_args__ = (
        CheckConstraint("amount_ml BETWEEN 1 AND 10000", name="amount_range"),
        Index("ix_water_entries_user_id_local_date", "user_id", "local_date"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    amount_ml: Mapped[int] = mapped_column(Integer, nullable=False)
    consumed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
