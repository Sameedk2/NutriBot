from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EmailToken, RefreshToken
from app.models.enums import EmailTokenPurpose
from app.services.maintenance import purge_expired_tokens
from tests.factories import create_refresh_token, create_user

pytestmark = pytest.mark.integration

NOW = datetime(2026, 10, 18, 12, 0, tzinfo=UTC)


async def count(session: AsyncSession, model: type) -> int:
    return int((await session.execute(select(func.count()).select_from(model))).scalar_one())


async def test_only_tokens_expired_beyond_the_grace_period_are_deleted(
    session: AsyncSession,
) -> None:
    user = await create_user(session)
    long_gone = await create_refresh_token(session, user, expires_at=NOW - timedelta(days=3))
    just_expired = await create_refresh_token(session, user, expires_at=NOW - timedelta(hours=2))
    live = await create_refresh_token(session, user, expires_at=NOW + timedelta(days=5))
    revoked_but_live = await create_refresh_token(
        session, user, expires_at=NOW + timedelta(days=5), revoked_at=NOW
    )  # kept: reuse detection needs revoked rows until they expire
    for offset, hashed in ((-3, "a" * 64), (3, "b" * 64)):
        session.add(
            EmailToken(
                user_id=user.id,
                purpose=EmailTokenPurpose.RESET_PASSWORD,
                token_hash=hashed,
                expires_at=NOW + timedelta(days=offset),
            )
        )
    await session.commit()

    result = await purge_expired_tokens(session, now=NOW)

    assert (result.refresh_tokens, result.email_tokens) == (1, 1)
    remaining = set((await session.execute(select(RefreshToken.id))).scalars())
    assert remaining == {just_expired.id, live.id, revoked_but_live.id}
    assert long_gone.id not in remaining
    assert await count(session, EmailToken) == 1


async def test_purge_is_idempotent(session: AsyncSession) -> None:
    user = await create_user(session)
    await create_refresh_token(session, user, expires_at=NOW - timedelta(days=9))
    await session.commit()
    assert (await purge_expired_tokens(session, now=NOW)).refresh_tokens == 1
    assert (await purge_expired_tokens(session, now=NOW)).refresh_tokens == 0
