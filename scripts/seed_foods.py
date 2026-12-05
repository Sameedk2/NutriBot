"""Load the starter Indian food catalogue: ``python -m scripts.seed_foods`` (idempotent)."""

import asyncio

from app.core.config import get_settings
from app.core.database import build_engine, build_session_factory
from app.core.logging import configure_logging
from app.services.food_seed import seed_foods


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json_logs=not settings.is_development)
    engine = build_engine(settings)
    try:
        async with build_session_factory(engine)() as session:
            result = await seed_foods(session)
        print(f"Seeded {result.total} foods ({result.created} new, {result.updated} updated)")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
