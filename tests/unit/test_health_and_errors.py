from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest_asyncio
from fastapi import APIRouter, FastAPI, Query

from app.api.dependencies import get_db_session, get_redis
from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.main import create_app


@pytest_asyncio.fixture
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    """Overrides the shared fixture to add throwaway routes for exercising error handling."""
    application = create_app(settings)
    router = APIRouter(prefix="/_test")

    @router.get("/not-found")
    async def not_found() -> None:
        raise NotFoundError("User not found", code="USER_NOT_FOUND")

    @router.get("/boom")
    async def boom() -> None:
        raise RuntimeError("db password=hunter2 at /srv/app/secret.py")

    @router.get("/validate")
    async def validate(age: int = Query(...)) -> dict[str, int]:
        return {"age": age}

    application.include_router(router)
    async with application.router.lifespan_context(application):
        yield application


class _OkSession:
    async def execute(self, _statement: Any) -> None:
        return None


class _BrokenSession:
    async def execute(self, _statement: Any) -> None:
        raise OSError("connection refused: postgres://user:pw@db/secret")


class _OkRedis:
    async def ping(self) -> bool:
        return True


class _BrokenRedis:
    async def ping(self) -> bool:
        raise ConnectionError("redis down")


async def test_health_is_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


async def test_request_id_is_generated_and_echoed(client: httpx.AsyncClient) -> None:
    generated = (await client.get("/health")).headers["X-Request-ID"]
    assert len(generated) == 32

    supplied = (await client.get("/health", headers={"X-Request-ID": "trace-abc-12345"})).headers
    assert supplied["X-Request-ID"] == "trace-abc-12345"


async def test_unsafe_request_id_is_replaced(client: httpx.AsyncClient) -> None:
    response = await client.get("/health", headers={"X-Request-ID": "bad id\twith spaces!"})
    assert response.headers["X-Request-ID"] != "bad id\twith spaces!"
    assert len(response.headers["X-Request-ID"]) == 32


async def test_health_db_ok(app: FastAPI, client: httpx.AsyncClient) -> None:
    async def ok() -> AsyncIterator[_OkSession]:
        yield _OkSession()

    app.dependency_overrides[get_db_session] = ok
    response = await client.get("/health/db")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


async def test_health_db_failure_returns_503_without_leaking(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    async def broken() -> AsyncIterator[_BrokenSession]:
        yield _BrokenSession()

    app.dependency_overrides[get_db_session] = broken
    response = await client.get("/health/db")
    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert "postgres://" not in response.text
    assert "secret" not in response.text


async def test_health_redis_ok_and_failure(app: FastAPI, client: httpx.AsyncClient) -> None:
    app.dependency_overrides[get_redis] = lambda: _OkRedis()
    assert (await client.get("/health/redis")).status_code == 200

    app.dependency_overrides[get_redis] = lambda: _BrokenRedis()
    response = await client.get("/health/redis")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "REDIS_UNAVAILABLE"


async def test_domain_error_uses_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get("/_test/not-found")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "USER_NOT_FOUND"
    assert error["message"] == "User not found"
    assert error["details"] is None
    assert error["request_id"] == response.headers["X-Request-ID"]


async def test_unknown_route_uses_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_validation_error_does_not_echo_input(client: httpx.AsyncClient) -> None:
    response = await client.get("/_test/validate", params={"age": "hunter2"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "query.age"
    assert "hunter2" not in response.text


async def test_unexpected_error_is_generic(client: httpx.AsyncClient) -> None:
    response = await client.get("/_test/boom")
    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "INTERNAL_SERVER_ERROR"
    assert error["request_id"]
    assert response.headers["X-Request-ID"] == error["request_id"]
    for leaked in ("hunter2", "/srv/app", "Traceback", "RuntimeError"):
        assert leaked not in response.text


async def test_openapi_and_docs_are_served(client: httpx.AsyncClient) -> None:
    schema = await client.get("/openapi.json")
    assert schema.status_code == 200
    assert "/health" in schema.json()["paths"]
    assert (await client.get("/docs")).status_code == 200
    assert (await client.get("/redoc")).status_code == 200


async def test_cors_allows_configured_origin_only(client: httpx.AsyncClient) -> None:
    allowed = await client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    denied = await client.get("/health", headers={"Origin": "http://evil.test"})
    assert "access-control-allow-origin" not in denied.headers
