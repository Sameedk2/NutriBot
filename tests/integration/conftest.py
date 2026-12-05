from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from tests.integration.db_utils import postgres_reachable, temporary_database, upgrade


@pytest.fixture(scope="session")
def migrated_database_url() -> Iterator[str]:
    """One database per test session, built exclusively through Alembic migrations."""
    if not postgres_reachable():
        pytest.skip("PostgreSQL not reachable")
    with temporary_database() as url:
        upgrade(url)
        yield url


@pytest_asyncio.fixture
async def engine(migrated_database_url: str) -> AsyncIterator[AsyncEngine]:
    async_engine = create_async_engine(migrated_database_url, poolclass=NullPool)
    yield async_engine
    await async_engine.dispose()


@pytest_asyncio.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """A session whose work is rolled back after each test.

    ``create_savepoint`` means ``session.commit()`` only releases a SAVEPOINT, so tests can
    "commit" prerequisites and then provoke (and recover from) constraint violations.
    """
    async with engine.connect() as connection:
        outer = await connection.begin()
        async with AsyncSession(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as db_session:
            yield db_session
        await outer.rollback()


# ------------------------------------------------------------------------------ API harness

import re  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402

import httpx  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from redis.asyncio import Redis  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.email_backends import EmailMessage  # noqa: E402
from tests.fake_google import FakeGoogle  # noqa: E402

TEST_REDIS_URL = "redis://127.0.0.1:6379/15"  # DB 15 is flushed between tests
GOOGLE_CLIENT_ID = "nutribot-test.apps.googleusercontent.com"
GOOGLE_REDIRECT_URI = "http://localhost:3000/auth/google/callback"


@dataclass
class Outbox:
    """Stands in for the email dispatcher so tests can read what would have been sent."""

    messages: list[EmailMessage] = field(default_factory=list)

    async def dispatch(self, message: EmailMessage) -> None:
        self.messages.append(message)

    def last_token(self) -> str:
        match = re.search(r"token=([^\s]+)", self.messages[-1].text_body)
        assert match, "no token link in the last email"
        return match.group(1)


def make_settings(database_url: str, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "testing",
        "database_url": database_url,
        "redis_url": TEST_REDIS_URL,
        "jwt_secret_key": "k" * 48,
        "rate_limit_enabled": False,
        "google_client_id": GOOGLE_CLIENT_ID,
        "google_client_secret": "g-secret",
        "google_redirect_uri": GOOGLE_REDIRECT_URI,
        # Cheap Argon2 so the suite stays fast; production defaults are in config.py.
        "argon2_memory_kib": 8,
        "argon2_time_cost": 1,
        "cors_origins": ["http://localhost:3000"],
        **overrides,
    }
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest_asyncio.fixture
async def clean_state(engine: AsyncEngine) -> AsyncIterator[None]:
    """Requests really commit, so wipe committed data (and Redis) around every API test."""

    async def wipe() -> None:
        async with engine.begin() as connection:
            await connection.execute(text("TRUNCATE users, foods CASCADE"))
        redis = Redis.from_url(TEST_REDIS_URL)
        await redis.flushdb()
        await redis.aclose()

    await wipe()
    yield
    await wipe()


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    """Tests override this fixture to tweak settings (e.g. enable rate limiting)."""
    return {}


@pytest_asyncio.fixture
async def api_app(
    migrated_database_url: str, clean_state: None, settings_overrides: dict[str, object]
) -> AsyncIterator[FastAPI]:
    application = create_app(make_settings(migrated_database_url, **settings_overrides))
    async with application.router.lifespan_context(application):
        application.state.email_dispatcher = Outbox()
        yield application


@pytest.fixture
def outbox(api_app: FastAPI) -> Outbox:
    dispatcher = api_app.state.email_dispatcher
    assert isinstance(dispatcher, Outbox)
    return dispatcher


@pytest_asyncio.fixture
async def api(api_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=api_app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest_asyncio.fixture
async def google(api_app: FastAPI) -> FakeGoogle:
    """Replaces the app's HTTP client (and the verifier holding it) with a fake Google."""
    from app.services.google_oauth import GoogleTokenVerifier

    fake = FakeGoogle(GOOGLE_CLIENT_ID, redirect_uri=GOOGLE_REDIRECT_URI)
    await api_app.state.http_client.aclose()
    api_app.state.http_client = fake.http_client()
    api_app.state.google_verifier = GoogleTokenVerifier(
        api_app.state.settings, api_app.state.http_client
    )
    return fake
