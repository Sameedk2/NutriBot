import uuid
from datetime import datetime

from sqlalchemy import delete, select, update

from app.models import EmailToken, OAuthIdentity, RefreshToken
from app.models.enums import AuthProvider, EmailTokenPurpose
from app.repositories.base import BaseRepository


class AuthRepository(BaseRepository):
    # ------------------------------------------------------------ refresh tokens

    async def add_refresh_token(
        self,
        *,
        user_id: uuid.UUID,
        family_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        token = RefreshToken(
            user_id=user_id, family_id=family_id, token_hash=token_hash, expires_at=expires_at
        )
        self._session.add(token)
        await self._session.flush()
        return token

    async def get_refresh_token_for_update(self, token_hash: str) -> RefreshToken | None:
        """Row-locks the token so two concurrent refreshes can't both rotate it."""
        result = await self._session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
        )
        return result.scalar_one_or_none()

    async def revoke_family(self, family_id: uuid.UUID, now: datetime) -> int:
        result = await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        return int(result.rowcount or 0)  # type: ignore[attr-defined]

    async def revoke_all_for_user(self, user_id: uuid.UUID, now: datetime) -> int:
        result = await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        return int(result.rowcount or 0)  # type: ignore[attr-defined]

    async def purge_expired(self, cutoff: datetime) -> tuple[int, int]:
        """Delete refresh and email tokens that expired before ``cutoff``.

        Returns ``(refresh_tokens, email_tokens)`` deleted. Callers pass a cutoff safely in the
        past: an expired token can no longer be used or replayed, so the row is just clutter.
        """
        refresh = await self._session.execute(
            delete(RefreshToken).where(RefreshToken.expires_at < cutoff)
        )
        email = await self._session.execute(
            delete(EmailToken).where(EmailToken.expires_at < cutoff)
        )
        return (
            int(refresh.rowcount or 0),  # type: ignore[attr-defined]
            int(email.rowcount or 0),  # type: ignore[attr-defined]
        )

    # ------------------------------------------------------------ email tokens

    async def invalidate_email_tokens(
        self, user_id: uuid.UUID, purpose: EmailTokenPurpose, now: datetime
    ) -> None:
        """A newly issued token supersedes any still-unused earlier ones."""
        await self._session.execute(
            update(EmailToken)
            .where(
                EmailToken.user_id == user_id,
                EmailToken.purpose == purpose,
                EmailToken.used_at.is_(None),
            )
            .values(used_at=now)
        )

    async def add_email_token(
        self,
        *,
        user_id: uuid.UUID,
        purpose: EmailTokenPurpose,
        token_hash: str,
        expires_at: datetime,
    ) -> EmailToken:
        token = EmailToken(
            user_id=user_id, purpose=purpose, token_hash=token_hash, expires_at=expires_at
        )
        self._session.add(token)
        await self._session.flush()
        return token

    async def consume_email_token(
        self, token_hash: str, purpose: EmailTokenPurpose, now: datetime
    ) -> uuid.UUID | None:
        """Atomically mark a valid, unused, unexpired token as used.

        Returns the owning user's id, or None. A single UPDATE ... RETURNING means a token
        can never be redeemed twice, even by two simultaneous requests.
        """
        result = await self._session.execute(
            update(EmailToken)
            .where(
                EmailToken.token_hash == token_hash,
                EmailToken.purpose == purpose,
                EmailToken.used_at.is_(None),
                EmailToken.expires_at > now,
            )
            .values(used_at=now)
            .returning(EmailToken.user_id)
        )
        return result.scalar_one_or_none()

    # ------------------------------------------------------------ external identities

    async def get_oauth_identity(
        self, provider: AuthProvider, subject: str
    ) -> OAuthIdentity | None:
        result = await self._session.execute(
            select(OAuthIdentity).where(
                OAuthIdentity.provider == provider, OAuthIdentity.subject == subject
            )
        )
        return result.scalar_one_or_none()

    async def get_oauth_identity_for_user(
        self, user_id: uuid.UUID, provider: AuthProvider
    ) -> OAuthIdentity | None:
        result = await self._session.execute(
            select(OAuthIdentity).where(
                OAuthIdentity.user_id == user_id, OAuthIdentity.provider == provider
            )
        )
        return result.scalar_one_or_none()

    async def add_oauth_identity(
        self, *, user_id: uuid.UUID, provider: AuthProvider, subject: str, email: str
    ) -> OAuthIdentity:
        identity = OAuthIdentity(user_id=user_id, provider=provider, subject=subject, email=email)
        self._session.add(identity)
        await self._session.flush()
        return identity
