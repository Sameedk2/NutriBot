"""Health probes against real PostgreSQL and Redis. Skips itself when they are unreachable."""

import os
import socket
from collections.abc import AsyncIterator
from urllib.parse import urlparse

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI

from app.core.config import Settings
from app.main import create_app

pytestmark = pytest.mark.integration

DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://nutribot:nutribot@127.0.0.1:5432/nutribot"
)
REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/0")


def _reachable(url: str) -> bool:
    parsed = urlparse(url)
    try:
        with socket.create_connection((parsed.hostname or "127.0.0.1", parsed.port or 0), 1):
            return True
    except OSError:
        return False


@pytest_asyncio.fixture
async def live_client() -> AsyncIterator[httpx.AsyncClient]:
    if not (_reachable(DATABASE_URL) and _reachable(REDIS_URL)):
        pytest.skip("PostgreSQL/Redis not reachable")
    settings = Settings(
        _env_file=None,
        app_env="testing",
        database_url=DATABASE_URL,
        redis_url=REDIS_URL,
    )
    app: FastAPI = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def test_db_and_redis_health_against_real_services(live_client: httpx.AsyncClient) -> None:
    assert (await live_client.get("/health/db")).status_code == 200
    assert (await live_client.get("/health/redis")).status_code == 200
