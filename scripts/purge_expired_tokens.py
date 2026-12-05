"""Delete long-expired refresh/email tokens: ``python -m scripts.purge_expired_tokens``."""

import asyncio

from app.core.config import get_settings
from app.core.database import build_engine, build_session_factory
from app.core.logging import configure_logging
from app.services.maintenance import purge_expired_tokens


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json_logs=not settings.is_development)
    engine = build_engine(settings)
    try:
        async with build_session_factory(engine)() as session:
            result = await purge_expired_tokens(session)
        print(
            f"Purged {result.refresh_tokens} refresh tokens and {result.email_tokens} email tokens"
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
