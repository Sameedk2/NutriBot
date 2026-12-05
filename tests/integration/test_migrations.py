import asyncio
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401
from app.core.database import Base
from tests.integration.db_utils import (
    alembic_config,
    downgrade,
    postgres_reachable,
    temporary_database,
    upgrade,
)

pytestmark = pytest.mark.integration


def test_there_is_exactly_one_migration_head() -> None:
    script = ScriptDirectory.from_config(alembic_config("postgresql+asyncpg://unused"))
    assert len(script.get_heads()) == 1


async def test_upgrade_creates_every_model_table(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        tables = set(await connection.run_sync(lambda c: inspect(c).get_table_names()))
    assert tables == set(Base.metadata.tables) | {"alembic_version"}


async def test_models_and_migrations_have_not_drifted(engine: AsyncEngine) -> None:
    """If this fails, a model changed without a matching Alembic migration."""

    def diff(sync_connection: Connection) -> list[Any]:
        context = MigrationContext.configure(
            sync_connection, opts={"compare_type": True, "compare_server_default": True}
        )
        return list(compare_metadata(context, Base.metadata))

    async with engine.connect() as connection:
        assert await connection.run_sync(diff) == []


async def test_required_extension_and_defaults_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        extensions = (await connection.execute(text("SELECT extname FROM pg_extension"))).scalars()
        assert "pg_trgm" in set(extensions)


def test_downgrade_to_base_and_upgrade_again() -> None:
    if not postgres_reachable():
        pytest.skip("PostgreSQL not reachable")

    async def table_names(url: str) -> set[str]:
        engine = create_async_engine(url, poolclass=NullPool)
        try:
            async with engine.connect() as connection:
                return set(await connection.run_sync(lambda c: inspect(c).get_table_names()))
        finally:
            await engine.dispose()

    with temporary_database() as url:
        upgrade(url)
        downgrade(url, "base")
        assert asyncio.run(table_names(url)) == {"alembic_version"}
        upgrade(url)  # must be re-runnable
        assert set(Base.metadata.tables) <= asyncio.run(table_names(url))
