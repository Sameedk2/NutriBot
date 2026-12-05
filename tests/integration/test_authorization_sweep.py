"""Phase 11: cross-cutting authorization checks that do not belong to a single feature."""

import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.services.profile_service import ProfileService
from tests.auth_helpers import bearer, register
from tests.integration.test_dashboard_api import (
    DASH,
    EXERCISE,
    MEALS,
    PROFILE,
    PROFILE_BODY,
    WATER,
    WEIGHT,
    eat,
    rice,
    signed_in,
)

pytestmark = pytest.mark.integration

# Operations that are public *on purpose*. Anything new that is not listed here and does not
# declare a security requirement in OpenAPI fails the test below, so a forgotten auth
# dependency cannot ship quietly.
PUBLIC_OPERATIONS = {
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/forgot-password"),
    ("POST", "/api/v1/auth/reset-password"),
    ("POST", "/api/v1/auth/verify-email"),
    ("POST", "/api/v1/auth/google"),
    ("GET", "/api/v1/auth/google/login"),
    ("GET", "/api/v1/auth/google/callback"),
}


# Authenticated by the refresh token in the body, not by the access token: signing out must work
# even when the access token has already expired.
BODY_AUTHENTICATED = {("POST", "/api/v1/auth/logout")}


def api_operations(app: FastAPI) -> list[tuple[str, str, dict[str, Any]]]:
    operations = []
    for path, methods in app.openapi()["paths"].items():
        if path.startswith("/api/v1"):
            for method, spec in methods.items():
                operations.append((method.upper(), path, spec))
    return operations


def concrete(path: str) -> str:
    return (
        path.replace("{food_id}", str(uuid.uuid4()))
        .replace("{meal_id}", str(uuid.uuid4()))
        .replace("{entry_id}", str(uuid.uuid4()))
    )


def test_only_the_intended_operations_are_public(api_app: FastAPI) -> None:
    unprotected = {(m, p) for m, p, spec in api_operations(api_app) if not spec.get("security")}
    assert unprotected == PUBLIC_OPERATIONS


@pytest.mark.parametrize("token", [None, "garbage", "Bearer-less"])
async def test_every_protected_operation_rejects_missing_or_bad_credentials(
    api: httpx.AsyncClient, api_app: FastAPI, token: str | None
) -> None:
    headers = {} if token is None else {"Authorization": f"Bearer {token}"}
    protected = [
        (m, p)
        for m, p, spec in api_operations(api_app)
        if spec.get("security") and (m, p) not in BODY_AUTHENTICATED
    ]
    assert len(protected) >= 30  # guards against the sweep silently covering nothing
    for method, path in protected:
        response = await api.request(method, concrete(path), headers=headers)
        assert response.status_code == 401, f"{method} {path} -> {response.status_code}"
        assert response.json()["error"]["code"] in {"NOT_AUTHENTICATED", "INVALID_TOKEN"}


async def test_token_of_a_deleted_user_is_rejected(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    headers = await signed_in(api, "ghost@example.com", profile=False)
    assert (await api.get("/api/v1/users/me", headers=headers)).status_code == 200
    async with engine.begin() as connection:
        await connection.execute(text("DELETE FROM users"))
    response = await api.get("/api/v1/users/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


async def test_dashboard_never_includes_another_users_data(api: httpx.AsyncClient) -> None:
    alice = await signed_in(api, "alice@example.com")
    bob = await signed_in(api, "bob@example.com")
    before = (await api.get(DASH, headers=bob)).json()

    food = await rice(api, alice)
    await eat(api, alice, food, 2000)
    await api.post(WATER, json={"amount_ml": 900}, headers=alice)
    await api.post(
        EXERCISE, json={"name": "Run", "duration_min": 30, "calories_burned": 250}, headers=alice
    )
    await api.post(WEIGHT, json={"weight_kg": 61.5}, headers=alice)
    alice_dash = (await api.get(DASH, headers=alice)).json()
    assert alice_dash != before  # the data really did land somewhere

    assert (await api.get(DASH, headers=bob)).json() == before
    assert (await api.get(MEALS, headers=bob)).json()["total"] == 0
    assert (await api.get(WEIGHT, headers=bob)).json()["total"] == 0
    assert (await api.get(EXERCISE, headers=bob)).json()["total"] == 0
    assert (await api.get(WATER, headers=bob)).json()["total_ml"] == 0


async def test_profile_is_only_reachable_as_your_own(api: httpx.AsyncClient) -> None:
    alice = await signed_in(api, "alice@example.com")
    bob = await signed_in(api, "bob@example.com", profile=False)
    # Bob has no profile; he must not be served Alice's.
    assert (await api.get(PROFILE, headers=bob)).status_code == 404
    # A client-supplied owner is refused rather than honoured.
    other = await api.put(
        PROFILE,
        json={**PROFILE_BODY, "user_id": str(uuid.uuid4())},
        headers=alice,
    )
    assert other.status_code == 422


async def test_profile_create_race_is_retried_once(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = ProfileService._upsert_once
    calls = 0

    async def flaky(self: ProfileService, *args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise IntegrityError("insert", {}, Exception("duplicate key"))
        return await original(self, *args, **kwargs)

    monkeypatch.setattr(ProfileService, "_upsert_once", flaky)
    headers = bearer((await register(api, "race@example.com"))["tokens"]["access_token"])
    response = await api.put(PROFILE, json=PROFILE_BODY, headers=headers)
    assert response.status_code == 201
    assert calls == 2


async def test_persistent_integrity_failure_is_a_generic_500(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def always(self: ProfileService, *args: Any, **kwargs: Any) -> Any:
        raise IntegrityError("INSERT secret_table", {"pw": "hunter2"}, Exception("dup"))

    monkeypatch.setattr(ProfileService, "_upsert_once", always)
    headers = bearer((await register(api, "race2@example.com"))["tokens"]["access_token"])
    response = await api.put(PROFILE, json=PROFILE_BODY, headers=headers)
    assert response.status_code == 500
    assert "secret_table" not in response.text
    assert "hunter2" not in response.text
