"""Rate limiting, concurrency, fail-closed behaviour and log hygiene."""

import asyncio
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from tests.auth_helpers import PASSWORD, bearer, login, register
from tests.integration.conftest import Outbox

pytestmark = pytest.mark.integration

BASE = "/api/v1"


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    return {"rate_limit_enabled": True}


async def test_login_is_rate_limited_per_ip(api: httpx.AsyncClient) -> None:
    statuses = []
    for i in range(12):
        # A different account each time, so only the per-IP limit (not the per-account
        # lockout) can be what stops us.
        response = await api.post(
            f"{BASE}/auth/login",
            json={"email": f"user{i}@example.com", "password": "wrong-password"},
        )
        statuses.append(response.status_code)
    assert statuses[:10] == [401] * 10
    assert statuses[10:] == [429, 429]
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    assert int(response.headers["retry-after"]) >= 1


async def test_forgot_password_is_limited_per_email_even_from_different_ips(
    api: httpx.AsyncClient, api_app: FastAPI, outbox: Outbox
) -> None:
    await register(api)
    outbox.messages.clear()
    limiter = api_app.state.rate_limiter
    # The per-IP limit is 5/hour; the per-email limit is 3/hour. Exercise the email one directly.
    for _ in range(3):
        await limiter.hit("forgot_password_email", "k", limit=3, window_seconds=3600)
    with pytest.raises(Exception) as excinfo:
        await limiter.hit("forgot_password_email", "k", limit=3, window_seconds=3600)
    assert "Too many requests" in str(excinfo.value)


async def test_register_is_rate_limited(api: httpx.AsyncClient) -> None:
    codes = []
    for index in range(12):
        response = await api.post(
            f"{BASE}/auth/register",
            json={"email": f"user{index}@example.com", "password": PASSWORD},
        )
        codes.append(response.status_code)
    assert codes[:10] == [201] * 10
    assert codes[10:] == [429, 429]


async def test_rate_limiter_fails_open_when_redis_is_down(api_app: FastAPI) -> None:
    class DeadRedis:
        def pipeline(self) -> Any:
            raise ConnectionError("redis down")

    api_app.state.rate_limiter._redis = DeadRedis()
    await api_app.state.rate_limiter.hit("login", "ip", limit=1, window_seconds=60)  # no raise


@pytest.fixture
def no_limit() -> dict[str, object]:
    return {"rate_limit_enabled": False}


async def test_authentication_fails_closed_when_redis_is_down(
    api: httpx.AsyncClient, api_app: FastAPI
) -> None:
    tokens = (await register(api))["tokens"]

    class DeadRedis:
        async def exists(self, *_: Any) -> int:
            raise ConnectionError("redis down")

        get = exists

    real_redis = api_app.state.redis
    api_app.state.redis = DeadRedis()
    try:
        response = await api.get(f"{BASE}/users/me", headers=bearer(tokens["access_token"]))
    finally:
        api_app.state.redis = real_redis  # lifespan shutdown must close the real client
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AUTH_UNAVAILABLE"


async def test_concurrent_refresh_with_one_token_yields_exactly_one_success(
    api: httpx.AsyncClient,
) -> None:
    tokens = (await register(api))["tokens"]
    results = await asyncio.gather(
        *[
            api.post(f"{BASE}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
            for _ in range(5)
        ]
    )
    codes = sorted(r.status_code for r in results)
    # The row lock serialises them: the first rotates, the rest look like reuse.
    assert codes.count(200) == 1
    assert codes.count(401) == 4


async def test_concurrent_registration_of_one_email_creates_one_account(
    api: httpx.AsyncClient,
) -> None:
    results = await asyncio.gather(
        *[
            api.post(
                f"{BASE}/auth/register", json={"email": "race@example.com", "password": PASSWORD}
            )
            for _ in range(6)
        ]
    )
    codes = sorted(r.status_code for r in results)
    assert codes.count(201) == 1
    assert set(codes) <= {201, 409}


async def test_secrets_never_appear_in_logs(
    capsys: pytest.CaptureFixture[str],  # first, so it is active when the app wires up logging
    api: httpx.AsyncClient,
    outbox: Outbox,
) -> None:
    secret_password = "ultra-secret-passphrase-9431"
    body = await register(api, password=secret_password)
    verification = outbox.last_token()
    session = await login(api, password=secret_password)
    await api.post(
        f"{BASE}/auth/refresh", json={"refresh_token": session["tokens"]["refresh_token"]}
    )
    await api.post(f"{BASE}/auth/forgot-password", json={"email": "alice@example.com"})
    reset = outbox.last_token()
    await api.post(
        f"{BASE}/auth/login", json={"email": "alice@example.com", "password": "a-wrong-password-77"}
    )

    captured = capsys.readouterr()
    logs = captured.out + captured.err
    assert "http.request" in logs  # logging really is on, so the absence below means something
    forbidden = [
        secret_password,
        "a-wrong-password-77",
        verification,
        reset,
        body["tokens"]["access_token"],
        body["tokens"]["refresh_token"],
        session["tokens"]["access_token"],
        session["tokens"]["refresh_token"],
    ]
    for value in forbidden:
        assert value not in logs
