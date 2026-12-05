import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import AuthProvider, EmailTokenPurpose
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, enum_type
from app.models.user import User


class OAuthIdentity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An external identity (e.g. a Google account) linked to a user."""

    __tablename__ = "oauth_identities"
    __table_args__ = (
        UniqueConstraint(
            "provider", "subject", name="uq_oauth_identities_provider_subject"
        ),  # one external account -> one user
        UniqueConstraint(
            "user_id", "provider", name="uq_oauth_identities_user_id_provider"
        ),  # one account per provider per user
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[AuthProvider] = mapped_column(
        enum_type(AuthProvider, "oauth_provider"), nullable=False
    )
    subject: Mapped[str] = mapped_column(String(255), nullable=False)  # Google "sub" claim
    email: Mapped[str | None] = mapped_column(String(320))  # email at link time (informational)

    user: Mapped[User] = relationship(back_populates="oauth_identities", lazy="raise")


class RefreshToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Opaque refresh token, stored only as a SHA-256 hash. One row per rotation step."""

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash"),
        Index("ix_refresh_tokens_user_id", "user_id"),
        Index("ix_refresh_tokens_family_id", "family_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmailToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Single-use token for email verification / password reset (stored hashed)."""

    __tablename__ = "email_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash"),
        Index("ix_email_tokens_user_id_purpose", "user_id", "purpose"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    purpose: Mapped[EmailTokenPurpose] = mapped_column(
        enum_type(EmailTokenPurpose, "email_token_purpose"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
