"""Phase 10: headers, size limits, Host check, throttling, injection and leak resistance."""

from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.main import create_app
from tests.auth_helpers import PASSWORD, bearer, login, register
from tests.integration.conftest import make_settings

pytestmark = pytest.mark.integration

BASE = "/api/v1"
SPOOF = {"X-Forwarded-For": "6.6.6.6"}


def error_code(response: httpx.Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


# ---------------------------------------------------------------- headers


async def test_api_responses_carry_security_headers(api: httpx.AsyncClient) -> None:
    response = await api.get(f"{BASE}/users/me")  # 401 path: errors get them too
    assert response.status_code == 401
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "strict-transport-security" not in response.headers  # not production


async def test_token_responses_are_not_cacheable(api: httpx.AsyncClient) -> None:
    await register(api)
    response = await api.post(
        f"{BASE}/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
    )
    assert response.headers["cache-control"] == "no-store"


async def test_docs_are_served_without_the_lockdown_csp(api: httpx.AsyncClient) -> None:
    response = await api.get("/docs")
    assert response.status_code == 200
    assert "content-security-policy" not in response.headers
    assert response.headers["x-content-type-options"] == "nosniff"
    assert (await api.get("/openapi.json")).status_code == 200


async def test_hsts_only_in_production(migrated_database_url: str, clean_state: None) -> None:
    settings = make_settings(
        migrated_database_url,
        app_env="production",
        email_backend="smtp",
        smtp_host="smtp.example.com",
        allowed_hosts=["test"],
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
    assert "max-age=" in response.headers["strict-transport-security"]


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
async def test_docs_can_be_disabled(
    migrated_database_url: str, clean_state: None, path: str
) -> None:
    app = create_app(make_settings(migrated_database_url, docs_enabled=False))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(path)
    assert response.status_code == 404
    assert error_code(response) == "NOT_FOUND"


# ---------------------------------------------------------------- request size


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    return {"max_request_body_bytes": 1000, "allowed_hosts": ["test"]}


async def test_declared_oversized_body_is_rejected_413(api: httpx.AsyncClient) -> None:
    response = await api.post(
        f"{BASE}/auth/login",
        content=b"x" * 5000,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413
    assert error_code(response) == "REQUEST_TOO_LARGE"
    assert response.json()["error"]["request_id"] == response.headers["x-request-id"]
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_streamed_oversized_body_is_rejected_413(api: httpx.AsyncClient) -> None:
    async def chunks() -> Any:
        for _ in range(10):
            yield b"x" * 500  # no Content-Length: chunked

    response = await api.post(
        f"{BASE}/auth/login", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413
    assert error_code(response) == "REQUEST_TOO_LARGE"


async def test_body_under_the_limit_is_processed(api: httpx.AsyncClient) -> None:
    response = await api.post(
        f"{BASE}/auth/login", json={"email": "nobody@example.com", "password": "x" * 20}
    )
    assert response.status_code == 401


# ---------------------------------------------------------------- Host header


async def test_unlisted_host_is_rejected(api_app: FastAPI) -> None:
    transport = httpx.ASGITransport(app=api_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://evil.example") as client:
        response = await client.get("/api/v1/users/me")
    assert response.status_code == 400
    assert error_code(response) == "INVALID_HOST"
    assert "x-request-id" in response.headers


@pytest.mark.parametrize("path", ["/health", "/health/redis"])
async def test_health_probes_work_with_any_host(api_app: FastAPI, path: str) -> None:
    transport = httpx.ASGITransport(app=api_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://10.1.2.3:8000") as client:
        assert (await client.get(path)).status_code == 200
        assert (await client.get("/api/v1/users/me")).status_code == 400  # others still checked


async def test_listed_host_with_port_is_accepted(api_app: FastAPI) -> None:
    transport = httpx.ASGITransport(app=api_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test:8000") as client:
        assert (await client.get("/health")).status_code == 200


# ---------------------------------------------------------------- injection / leaks

INJECTIONS = [
    "' OR '1'='1",
    "'; DROP TABLE users; --",
    "admin'--",
    "%' OR 1=1 --",
    '" OR ""="',
    "\\",
    "\x00",
]


@pytest.mark.parametrize("payload", INJECTIONS)
async def test_injection_strings_in_login_are_just_bad_credentials(
    api: httpx.AsyncClient, payload: str
) -> None:
    await register(api)
    response = await api.post(
        f"{BASE}/auth/login", json={"email": payload, "password": payload or "x"}
    )
    assert response.status_code in (401, 422)
    assert "sql" not in response.text.lower()
    assert (await login(api))["tokens"][
        "access_token"
    ]  # users table intact, real login still works


@pytest.mark.parametrize("payload", INJECTIONS)
async def test_injection_strings_in_food_search_are_inert(
    api: httpx.AsyncClient, payload: str
) -> None:
    tokens = await register(api)
    response = await api.get(
        f"{BASE}/foods", params={"q": payload}, headers=bearer(tokens["tokens"]["access_token"])
    )
    assert response.status_code in (200, 422)
    assert "sql" not in response.text.lower()


async def test_percent_and_underscore_are_not_wildcards(api: httpx.AsyncClient) -> None:
    tokens = await register(api)
    headers = bearer(tokens["tokens"]["access_token"])
    for q in ("%", "_", "%%"):
        response = await api.get(f"{BASE}/foods", params={"q": q}, headers=headers)
        assert response.status_code == 200
        assert response.json()["items"] == []  # empty catalogue; a wildcard would match all


async def test_405_uses_the_envelope(api: httpx.AsyncClient) -> None:
    response = await api.delete(f"{BASE}/auth/login")
    assert response.status_code == 405
    assert error_code(response)
    assert "Traceback" not in response.text


async def test_unexpected_error_leaks_nothing(api_app: FastAPI, api: httpx.AsyncClient) -> None:
    @api_app.get("/boom-secret")
    async def boom() -> None:
        raise RuntimeError("postgresql://nutribot:hunter2@db/secret /srv/app/x.py")

    response = await api.get("/boom-secret")
    assert response.status_code == 500
    assert error_code(response) == "INTERNAL_SERVER_ERROR"
    for leaked in ("hunter2", "postgresql", "/srv/app", "Traceback", "RuntimeError"):
        assert leaked not in response.text


# ---------------------------------------------------------------- throttling


class TestLoginLockout:
    @pytest.fixture
    def settings_overrides(self) -> dict[str, object]:
        return {"rate_limit_enabled": True, "login_max_failures": 3, "allowed_hosts": ["test"]}

    async def bad(self, api: httpx.AsyncClient, email: str = "alice@example.com") -> int:
        response = await api.post(
            f"{BASE}/auth/login", json={"email": email, "password": "wrong-password-1"}
        )
        return response.status_code

    async def test_account_locks_after_repeated_failures(self, api: httpx.AsyncClient) -> None:
        await register(api)
        assert [await self.bad(api) for _ in range(3)] == [401, 401, 401]
        response = await api.post(
            f"{BASE}/auth/login",
            json={"email": "alice@example.com", "password": "wrong-password-1"},
        )
        assert response.status_code == 429
        assert int(response.headers["retry-after"]) >= 1

    async def test_correct_password_is_refused_while_locked(self, api: httpx.AsyncClient) -> None:
        await register(api)
        for _ in range(3):
            await self.bad(api)
        response = await api.post(
            f"{BASE}/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
        )
        assert response.status_code == 429

    async def test_lockout_is_case_insensitive_on_email(self, api: httpx.AsyncClient) -> None:
        await register(api)
        for email in ("ALICE@example.com", "Alice@Example.com", "alice@example.com"):
            await self.bad(api, email)
        assert await self.bad(api, "aLiCe@example.com") == 429

    async def test_unknown_emails_lock_identically(self, api: httpx.AsyncClient) -> None:
        for _ in range(3):
            assert await self.bad(api, "ghost@example.com") == 401
        assert await self.bad(api, "ghost@example.com") == 429  # no account enumeration

    async def test_success_resets_the_counter(self, api: httpx.AsyncClient) -> None:
        await register(api)
        for _ in range(2):
            await self.bad(api)
        await login(api)
        for _ in range(2):  # would be the 3rd/4th failure had the counter not been reset
            assert await self.bad(api) == 401

    async def test_other_accounts_are_unaffected(self, api: httpx.AsyncClient) -> None:
        await register(api)
        await register(api, email="bob@example.com")
        for _ in range(3):
            await self.bad(api)
        assert (await login(api, "bob@example.com"))["tokens"]["access_token"]


class TestGlobalApiLimit:
    @pytest.fixture
    def settings_overrides(self) -> dict[str, object]:
        return {
            "rate_limit_enabled": True,
            "api_rate_limit_per_minute": 3,
            "trusted_proxies": ["127.0.0.1"],
            "allowed_hosts": ["test"],
        }

    async def test_flood_is_limited_per_client(self, api: httpx.AsyncClient) -> None:
        statuses = [(await api.get(f"{BASE}/users/me")).status_code for _ in range(5)]
        assert statuses == [401, 401, 401, 429, 429]

    async def test_health_is_not_limited(self, api: httpx.AsyncClient) -> None:
        for _ in range(10):
            assert (await api.get("/health")).status_code == 200

    async def test_forwarded_for_from_trusted_proxy_separates_clients(
        self, api: httpx.AsyncClient
    ) -> None:
        for _ in range(3):
            await api.get(f"{BASE}/users/me", headers={"X-Forwarded-For": "198.51.100.1"})
        blocked = await api.get(f"{BASE}/users/me", headers={"X-Forwarded-For": "198.51.100.1"})
        other = await api.get(f"{BASE}/users/me", headers={"X-Forwarded-For": "198.51.100.2"})
        assert (blocked.status_code, other.status_code) == (429, 401)

    async def test_prepended_spoof_does_not_evade_the_limit(self, api: httpx.AsyncClient) -> None:
        # The attacker rotates a fake leftmost value; the proxy-appended hop stays the same.
        statuses = []
        for i in range(5):
            headers = {"X-Forwarded-For": f"10.{i}.0.1, 198.51.100.9"}
            statuses.append((await api.get(f"{BASE}/users/me", headers=headers)).status_code)
        assert statuses[-2:] == [429, 429]


class TestUntrustedProxyHeader:
    @pytest.fixture
    def settings_overrides(self) -> dict[str, object]:
        return {
            "rate_limit_enabled": True,
            "api_rate_limit_per_minute": 3,
            "allowed_hosts": ["test"],
        }

    async def test_forwarded_for_is_ignored_without_trusted_proxies(
        self, api: httpx.AsyncClient
    ) -> None:
        statuses = []
        for i in range(5):
            headers = {"X-Forwarded-For": f"203.0.113.{i}"}
            statuses.append((await api.get(f"{BASE}/users/me", headers=headers)).status_code)
        assert statuses == [401, 401, 401, 429, 429]


async def test_nul_character_in_a_body_field_is_a_client_error(api: httpx.AsyncClient) -> None:
    tokens = await register(api)
    response = await api.post(
        f"{BASE}/foods",
        headers=bearer(tokens["tokens"]["access_token"]),
        json={
            "name": "Bad\u0000Food",
            "calories_per_100g": 100,
            "protein_g_per_100g": 1,
            "carbs_g_per_100g": 1,
            "fat_g_per_100g": 1,
        },
    )
    assert response.status_code in (201, 422)
    assert response.status_code != 500
    assert "sql" not in response.text.lower()


async def test_nul_in_search_is_rejected_as_invalid_input(api: httpx.AsyncClient) -> None:
    tokens = await register(api)
    response = await api.get(
        f"{BASE}/foods", params={"q": "a\x00b"}, headers=bearer(tokens["tokens"]["access_token"])
    )
    assert response.status_code == 422
    assert error_code(response) == "INVALID_INPUT"
    assert "invalid byte" not in response.text
