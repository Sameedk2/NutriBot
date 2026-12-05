"""End-to-end tests of the email/password flows against real PostgreSQL and Redis."""

from datetime import timedelta

import httpx
import jwt
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.security import create_access_token
from app.utils.helpers import utc_now
from tests.auth_helpers import NEW_PASSWORD, PASSWORD, bearer, login, register
from tests.integration.conftest import Outbox, make_settings

pytestmark = pytest.mark.integration

BASE = "/api/v1"


# ------------------------------------------------------------------------------ registration


async def test_register_creates_account_signs_in_and_sends_verification(
    api: httpx.AsyncClient, outbox: Outbox, engine: AsyncEngine
) -> None:
    body = await register(api, "Alice@Example.COM", full_name="Alice")

    assert body["user"]["email"] == "alice@example.com"  # normalised
    assert body["user"]["is_verified"] is False
    assert body["user"]["has_password"] is True
    assert body["tokens"]["token_type"] == "bearer"
    assert "password" not in str(body).lower().replace("has_password", "")

    assert len(outbox.messages) == 1
    assert outbox.messages[0].to == "alice@example.com"
    assert "verify-email?token=" in outbox.messages[0].text_body

    async with engine.connect() as connection:
        stored = (await connection.execute(text("SELECT password_hash FROM users"))).scalar_one()
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored


async def test_new_access_token_works_immediately(api: httpx.AsyncClient) -> None:
    body = await register(api)
    me = await api.get(f"{BASE}/users/me", headers=bearer(body["tokens"]["access_token"]))
    assert me.status_code == 200
    assert me.json()["id"] == body["user"]["id"]


@pytest.mark.parametrize("second_email", ["alice@example.com", "ALICE@example.com"])
async def test_duplicate_email_is_rejected_case_insensitively(
    api: httpx.AsyncClient, second_email: str
) -> None:
    await register(api)
    response = await api.post(
        f"{BASE}/auth/register", json={"email": second_email, "password": PASSWORD}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


@pytest.mark.parametrize(
    "password", ["short", "x" * 129, "          ", "password123", "alice@example.com"]
)
async def test_weak_passwords_are_rejected_without_echoing_them(
    api: httpx.AsyncClient, password: str
) -> None:
    response = await api.post(
        f"{BASE}/auth/register", json={"email": "alice@example.com", "password": password}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert password.strip() == "" or password not in response.text


async def test_invalid_email_is_rejected(api: httpx.AsyncClient) -> None:
    response = await api.post(
        f"{BASE}/auth/register", json={"email": "not-an-email", "password": PASSWORD}
    )
    assert response.status_code == 422


# ------------------------------------------------------------------------------ login


async def test_login_success_updates_last_login(api: httpx.AsyncClient) -> None:
    await register(api)
    body = await login(api)
    assert body["user"]["last_login_at"] is not None
    assert body["tokens"]["access_token"]


async def test_wrong_password_and_unknown_email_look_identical(api: httpx.AsyncClient) -> None:
    await register(api)
    wrong = await api.post(
        f"{BASE}/auth/login", json={"email": "alice@example.com", "password": "nope-nope-nope"}
    )
    unknown = await api.post(
        f"{BASE}/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


async def test_disabled_account_cannot_log_in_or_use_existing_token(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    body = await register(api)
    async with engine.begin() as connection:
        await connection.execute(text("UPDATE users SET is_active = false"))

    response = await api.post(
        f"{BASE}/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_DISABLED"

    me = await api.get(f"{BASE}/users/me", headers=bearer(body["tokens"]["access_token"]))
    assert me.status_code == 403

    refresh = await api.post(
        f"{BASE}/auth/refresh", json={"refresh_token": body["tokens"]["refresh_token"]}
    )
    assert refresh.status_code == 401


# ------------------------------------------------------------------------------ access tokens


async def test_missing_token_is_401(api: httpx.AsyncClient) -> None:
    response = await api.get(f"{BASE}/users/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("token", ["garbage", "a.b.c", ""])
async def test_malformed_token_is_401(api: httpx.AsyncClient, token: str) -> None:
    response = await api.get(f"{BASE}/users/me", headers=bearer(token))
    assert response.status_code == 401


async def test_expired_token_is_rejected_with_specific_code(
    api: httpx.AsyncClient, migrated_database_url: str
) -> None:
    body = await register(api)
    settings = make_settings(migrated_database_url)
    long_ago = utc_now() - timedelta(hours=2)
    token, _ = create_access_token(settings, _uuid(body["user"]["id"]), now=long_ago)

    response = await api.get(f"{BASE}/users/me", headers=bearer(token))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


async def test_token_signed_with_another_key_is_rejected(
    api: httpx.AsyncClient, migrated_database_url: str
) -> None:
    body = await register(api)
    forged, _ = create_access_token(
        make_settings(migrated_database_url, jwt_secret_key="z" * 48), _uuid(body["user"]["id"])
    )
    response = await api.get(f"{BASE}/users/me", headers=bearer(forged))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


async def test_unsigned_alg_none_token_is_rejected(api: httpx.AsyncClient) -> None:
    body = await register(api)
    now = int(utc_now().timestamp())
    unsigned = jwt.encode(
        {
            "sub": body["user"]["id"],
            "jti": "x",
            "type": "access",
            "iat": now,
            "iat_ms": now * 1000,
            "exp": now + 600,
        },
        key="",
        algorithm="none",
    )
    response = await api.get(f"{BASE}/users/me", headers=bearer(unsigned))
    assert response.status_code == 401


async def test_refresh_token_cannot_be_used_as_access_token(api: httpx.AsyncClient) -> None:
    body = await register(api)
    response = await api.get(f"{BASE}/users/me", headers=bearer(body["tokens"]["refresh_token"]))
    assert response.status_code == 401


# ------------------------------------------------------------------------------ refresh rotation


async def test_refresh_rotates_the_token_pair(api: httpx.AsyncClient) -> None:
    first = (await register(api))["tokens"]
    response = await api.post(
        f"{BASE}/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert response.status_code == 200
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert second["access_token"] != first["access_token"]

    me = await api.get(f"{BASE}/users/me", headers=bearer(second["access_token"]))
    assert me.status_code == 200


async def test_reusing_a_rotated_refresh_token_revokes_the_whole_session(
    api: httpx.AsyncClient,
) -> None:
    first = (await register(api))["tokens"]
    second = (
        await api.post(f"{BASE}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    ).json()

    # An attacker (or a buggy client) replays the already-used token...
    replay = await api.post(f"{BASE}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"

    # ...and the legitimate, newer token in the same family is now dead as well.
    after = await api.post(f"{BASE}/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert after.status_code == 401


async def test_independent_sessions_are_not_affected_by_each_others_reuse(
    api: httpx.AsyncClient,
) -> None:
    await register(api)
    phone = (await login(api))["tokens"]
    laptop = (await login(api))["tokens"]

    rotated = await api.post(f"{BASE}/auth/refresh", json={"refresh_token": phone["refresh_token"]})
    assert rotated.status_code == 200
    await api.post(f"{BASE}/auth/refresh", json={"refresh_token": phone["refresh_token"]})  # reuse

    still_ok = await api.post(
        f"{BASE}/auth/refresh", json={"refresh_token": laptop["refresh_token"]}
    )
    assert still_ok.status_code == 200


async def test_expired_refresh_token_is_rejected(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    tokens = (await register(api))["tokens"]
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE refresh_tokens SET expires_at = now() - interval '1 minute'")
        )
    response = await api.post(
        f"{BASE}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "REFRESH_TOKEN_EXPIRED"


async def test_unknown_refresh_token_is_rejected(api: httpx.AsyncClient) -> None:
    response = await api.post(f"{BASE}/auth/refresh", json={"refresh_token": "x" * 64})
    assert response.status_code == 401


async def test_refresh_tokens_are_stored_hashed(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    tokens = (await register(api))["tokens"]
    async with engine.connect() as connection:
        stored = (
            await connection.execute(text("SELECT token_hash FROM refresh_tokens"))
        ).scalar_one()
    assert stored != tokens["refresh_token"]
    assert len(stored) == 64


# ------------------------------------------------------------------------------ logout


async def test_logout_kills_refresh_token_and_current_access_token(
    api: httpx.AsyncClient,
) -> None:
    tokens = (await register(api))["tokens"]
    response = await api.post(
        f"{BASE}/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=bearer(tokens["access_token"]),
    )
    assert response.status_code == 204

    me = await api.get(f"{BASE}/users/me", headers=bearer(tokens["access_token"]))
    assert me.status_code == 401
    assert me.json()["error"]["code"] == "TOKEN_REVOKED"

    refresh = await api.post(
        f"{BASE}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh.status_code == 401


async def test_logout_only_affects_that_session(api: httpx.AsyncClient) -> None:
    await register(api)
    phone = (await login(api))["tokens"]
    laptop = (await login(api))["tokens"]
    await api.post(f"{BASE}/auth/logout", json={"refresh_token": phone["refresh_token"]})

    me = await api.get(f"{BASE}/users/me", headers=bearer(laptop["access_token"]))
    assert me.status_code == 200


async def test_logout_with_unknown_token_is_still_204(api: httpx.AsyncClient) -> None:
    response = await api.post(f"{BASE}/auth/logout", json={"refresh_token": "x" * 64})
    assert response.status_code == 204


async def test_logout_all_ends_every_session(api: httpx.AsyncClient) -> None:
    await register(api)
    phone = (await login(api))["tokens"]
    laptop = (await login(api))["tokens"]

    response = await api.post(f"{BASE}/auth/logout-all", headers=bearer(phone["access_token"]))
    assert response.status_code == 204

    for tokens in (phone, laptop):
        me = await api.get(f"{BASE}/users/me", headers=bearer(tokens["access_token"]))
        assert me.status_code == 401
        refresh = await api.post(
            f"{BASE}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        assert refresh.status_code == 401

    fresh = await login(api)  # logging in again works and is not caught by the old cut-off
    me = await api.get(f"{BASE}/users/me", headers=bearer(fresh["tokens"]["access_token"]))
    assert me.status_code == 200


# ------------------------------------------------------------------------------ change password


async def test_change_password_rotates_sessions_and_credentials(api: httpx.AsyncClient) -> None:
    await register(api)
    other_device = (await login(api))["tokens"]
    this_device = (await login(api))["tokens"]

    response = await api.post(
        f"{BASE}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=bearer(this_device["access_token"]),
    )
    assert response.status_code == 200
    fresh = response.json()

    # Other sessions and the old access token are gone; the fresh pair works.
    assert (
        await api.get(f"{BASE}/users/me", headers=bearer(other_device["access_token"]))
    ).status_code == 401
    assert (
        await api.get(f"{BASE}/users/me", headers=bearer(this_device["access_token"]))
    ).status_code == 401
    assert (
        await api.get(f"{BASE}/users/me", headers=bearer(fresh["access_token"]))
    ).status_code == 200

    old = await api.post(
        f"{BASE}/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
    )
    assert old.status_code == 401
    await login(api, password=NEW_PASSWORD)


async def test_change_password_requires_correct_current_password(api: httpx.AsyncClient) -> None:
    tokens = (await register(api))["tokens"]
    response = await api.post(
        f"{BASE}/auth/change-password",
        json={"current_password": "totally wrong pw", "new_password": NEW_PASSWORD},
        headers=bearer(tokens["access_token"]),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_CURRENT_PASSWORD"


async def test_change_password_rejects_same_password_and_weak_password(
    api: httpx.AsyncClient,
) -> None:
    tokens = (await register(api))["tokens"]
    headers = bearer(tokens["access_token"])
    same = await api.post(
        f"{BASE}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": PASSWORD},
        headers=headers,
    )
    assert same.status_code == 400
    assert same.json()["error"]["code"] == "PASSWORD_UNCHANGED"
    weak = await api.post(
        f"{BASE}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "short"},
        headers=headers,
    )
    assert weak.status_code == 422


async def test_change_password_requires_authentication(api: httpx.AsyncClient) -> None:
    response = await api.post(
        f"{BASE}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 401


# ------------------------------------------------------------------------------ password reset


async def test_forgot_password_does_not_reveal_whether_an_account_exists(
    api: httpx.AsyncClient, outbox: Outbox
) -> None:
    await register(api)
    outbox.messages.clear()

    known = await api.post(f"{BASE}/auth/forgot-password", json={"email": "alice@example.com"})
    unknown = await api.post(f"{BASE}/auth/forgot-password", json={"email": "ghost@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert len(outbox.messages) == 1  # only the real account got an email
    assert outbox.messages[0].to == "alice@example.com"


async def test_full_password_reset_flow(api: httpx.AsyncClient, outbox: Outbox) -> None:
    tokens = (await register(api))["tokens"]
    outbox.messages.clear()
    await api.post(f"{BASE}/auth/forgot-password", json={"email": "alice@example.com"})
    reset_token = outbox.last_token()

    response = await api.post(
        f"{BASE}/auth/reset-password", json={"token": reset_token, "new_password": NEW_PASSWORD}
    )
    assert response.status_code == 200

    # Everything signed in before the reset is logged out; the new password works.
    assert (
        await api.get(f"{BASE}/users/me", headers=bearer(tokens["access_token"]))
    ).status_code == 401
    assert (
        await api.post(f"{BASE}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    ).status_code == 401
    body = await login(api, password=NEW_PASSWORD)
    assert body["user"]["is_verified"] is True  # the emailed link proved ownership of the address


async def test_reset_token_is_single_use(api: httpx.AsyncClient, outbox: Outbox) -> None:
    await register(api)
    await api.post(f"{BASE}/auth/forgot-password", json={"email": "alice@example.com"})
    token = outbox.last_token()
    first = await api.post(
        f"{BASE}/auth/reset-password", json={"token": token, "new_password": NEW_PASSWORD}
    )
    second = await api.post(
        f"{BASE}/auth/reset-password", json={"token": token, "new_password": "yet another phrase"}
    )
    assert first.status_code == 200
    assert second.status_code == 400
    assert second.json()["error"]["code"] == "INVALID_OR_EXPIRED_TOKEN"


async def test_newer_reset_request_invalidates_the_older_link(
    api: httpx.AsyncClient, outbox: Outbox
) -> None:
    await register(api)
    await api.post(f"{BASE}/auth/forgot-password", json={"email": "alice@example.com"})
    old_token = outbox.last_token()
    await api.post(f"{BASE}/auth/forgot-password", json={"email": "alice@example.com"})

    response = await api.post(
        f"{BASE}/auth/reset-password", json={"token": old_token, "new_password": NEW_PASSWORD}
    )
    assert response.status_code == 400


async def test_expired_reset_token_is_rejected(
    api: httpx.AsyncClient, outbox: Outbox, engine: AsyncEngine
) -> None:
    await register(api)
    await api.post(f"{BASE}/auth/forgot-password", json={"email": "alice@example.com"})
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE email_tokens SET expires_at = now() - interval '1 second'")
        )
    response = await api.post(
        f"{BASE}/auth/reset-password",
        json={"token": outbox.last_token(), "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 400


async def test_garbage_reset_token_and_weak_new_password(api: httpx.AsyncClient) -> None:
    garbage = await api.post(
        f"{BASE}/auth/reset-password", json={"token": "x" * 40, "new_password": NEW_PASSWORD}
    )
    assert garbage.status_code == 400
    weak = await api.post(
        f"{BASE}/auth/reset-password", json={"token": "x" * 40, "new_password": "short"}
    )
    assert weak.status_code == 422


async def test_verification_token_cannot_be_used_to_reset_a_password(
    api: httpx.AsyncClient, outbox: Outbox
) -> None:
    await register(api)
    verification_token = outbox.last_token()
    response = await api.post(
        f"{BASE}/auth/reset-password",
        json={"token": verification_token, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 400


# ------------------------------------------------------------------------------ email verification


async def test_email_verification_flow(api: httpx.AsyncClient, outbox: Outbox) -> None:
    tokens = (await register(api))["tokens"]
    token = outbox.last_token()

    response = await api.post(f"{BASE}/auth/verify-email", json={"token": token})
    assert response.status_code == 200

    me = await api.get(f"{BASE}/users/me", headers=bearer(tokens["access_token"]))
    assert me.json()["is_verified"] is True

    again = await api.post(f"{BASE}/auth/verify-email", json={"token": token})
    assert again.status_code == 400  # single use


async def test_resend_verification_replaces_the_old_link(
    api: httpx.AsyncClient, outbox: Outbox
) -> None:
    tokens = (await register(api))["tokens"]
    old = outbox.last_token()

    response = await api.post(
        f"{BASE}/auth/resend-verification", headers=bearer(tokens["access_token"])
    )
    assert response.status_code == 204
    assert len(outbox.messages) == 2
    assert (await api.post(f"{BASE}/auth/verify-email", json={"token": old})).status_code == 400
    assert (
        await api.post(f"{BASE}/auth/verify-email", json={"token": outbox.last_token()})
    ).status_code == 200


async def test_resend_is_a_no_op_for_verified_users(api: httpx.AsyncClient, outbox: Outbox) -> None:
    tokens = (await register(api))["tokens"]
    await api.post(f"{BASE}/auth/verify-email", json={"token": outbox.last_token()})
    outbox.messages.clear()
    response = await api.post(
        f"{BASE}/auth/resend-verification", headers=bearer(tokens["access_token"])
    )
    assert response.status_code == 204
    assert outbox.messages == []


async def test_a_failing_email_backend_does_not_break_registration(
    api: httpx.AsyncClient, api_app: object
) -> None:
    class Broken:
        async def dispatch(self, message: object) -> None:
            raise OSError("smtp down")

    api_app.state.email_dispatcher = Broken()  # type: ignore[attr-defined]
    response = await api.post(
        f"{BASE}/auth/register", json={"email": "bob@example.com", "password": PASSWORD}
    )
    assert response.status_code == 201


# ------------------------------------------------------------------------------ users/me


async def test_update_profile_name(api: httpx.AsyncClient) -> None:
    tokens = (await register(api))["tokens"]
    response = await api.patch(
        f"{BASE}/users/me", json={"full_name": "Alice A."}, headers=bearer(tokens["access_token"])
    )
    assert response.status_code == 200
    assert response.json()["full_name"] == "Alice A."
    assert "password_hash" not in response.text


async def test_users_are_isolated_from_each_other(api: httpx.AsyncClient) -> None:
    alice = await register(api, "alice@example.com")
    bob = await register(api, "bob@example.com")
    me_alice = await api.get(f"{BASE}/users/me", headers=bearer(alice["tokens"]["access_token"]))
    me_bob = await api.get(f"{BASE}/users/me", headers=bearer(bob["tokens"]["access_token"]))
    assert me_alice.json()["email"] == "alice@example.com"
    assert me_bob.json()["email"] == "bob@example.com"


# ------------------------------------------------------------------------------ helpers


def _uuid(value: str):  # type: ignore[no-untyped-def]
    import uuid

    return uuid.UUID(value)


async def test_tokens_minted_in_the_same_millisecond_as_a_revocation_stay_valid(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: the revocation cut-off must never catch the pair issued right after it."""
    from app.services import token_service

    tokens = (await register(api))["tokens"]
    frozen = utc_now()
    monkeypatch.setattr(token_service, "utc_now", lambda: frozen)

    response = await api.post(
        f"{BASE}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=bearer(tokens["access_token"]),
    )
    assert response.status_code == 200
    fresh = response.json()["access_token"]
    assert (await api.get(f"{BASE}/users/me", headers=bearer(fresh))).status_code == 200
