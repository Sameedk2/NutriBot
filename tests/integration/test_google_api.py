"""Google sign-in end to end: real app, PostgreSQL and Redis; only Google itself is faked."""

import asyncio
import json
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.auth_helpers import NEW_PASSWORD, PASSWORD, bearer, login, register
from tests.fake_google import MISSING, FakeGoogle
from tests.integration.conftest import (
    GOOGLE_CLIENT_ID,
    GOOGLE_REDIRECT_URI,
    TEST_REDIS_URL,
    Outbox,
)

pytestmark = pytest.mark.integration

BASE = "/api/v1"
STATE_COOKIE = "nutribot_oauth_state"


async def google_sign_in(
    api: httpx.AsyncClient, google: FakeGoogle, **claims: Any
) -> httpx.Response:
    return await api.post(f"{BASE}/auth/google", json={"id_token": google.make_id_token(**claims)})


async def count(engine: AsyncEngine, table: str) -> int:
    query = text(f"SELECT count(*) FROM {table}")  # noqa: S608 - fixed table names, test-only
    async with engine.connect() as connection:
        return int((await connection.execute(query)).scalar_one())


# ---------- new accounts


async def test_first_google_sign_in_creates_a_verified_passwordless_account(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    response = await google_sign_in(api, google)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["user"]["email"] == "alice@gmail.com"
    assert body["user"]["is_verified"] is True
    assert body["user"]["has_password"] is False
    assert body["user"]["full_name"] == "Alice Example"
    assert body["user"]["profile_picture"].startswith("https://")

    me = await api.get(f"{BASE}/users/me", headers=bearer(body["tokens"]["access_token"]))
    assert me.status_code == 200 and me.json()["id"] == body["user"]["id"]

    async with engine.connect() as connection:
        row = (
            await connection.execute(text("SELECT provider, subject, email FROM oauth_identities"))
        ).one()
        assert tuple(row) == ("google", "google-sub-1", "alice@gmail.com")
        stored = (await connection.execute(text("SELECT password_hash FROM users"))).scalar_one()
        assert stored is None


async def test_google_tokens_work_like_any_other_session(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    tokens = (await google_sign_in(api, google)).json()["tokens"]
    rotated = await api.post(
        f"{BASE}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert rotated.status_code == 200
    replay = await api.post(f"{BASE}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert replay.status_code == 401  # rotation + reuse detection apply here too
    out = await api.post(
        f"{BASE}/auth/logout",
        json={"refresh_token": rotated.json()["refresh_token"]},
        headers=bearer(rotated.json()["access_token"]),
    )
    assert out.status_code == 204


async def test_repeat_sign_in_returns_the_same_account_and_does_not_duplicate(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    first = (await google_sign_in(api, google)).json()
    second = (await google_sign_in(api, google)).json()
    assert first["user"]["id"] == second["user"]["id"]
    assert second["user"]["last_login_at"] is not None
    assert await count(engine, "users") == 1
    assert await count(engine, "oauth_identities") == 1


async def test_the_google_subject_is_the_identity_not_the_email(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    first = (await google_sign_in(api, google, email="old@gmail.com")).json()
    # The person renames their Google address; same `sub`, so same NutriBot account.
    second = (await google_sign_in(api, google, email="renamed@gmail.com")).json()
    assert first["user"]["id"] == second["user"]["id"]
    assert second["user"]["email"] == "old@gmail.com"
    assert await count(engine, "users") == 1


async def test_two_different_google_accounts_are_two_users(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    a = (await google_sign_in(api, google, sub="sub-a", email="a@gmail.com")).json()
    b = (await google_sign_in(api, google, sub="sub-b", email="b@gmail.com")).json()
    assert a["user"]["id"] != b["user"]["id"]
    assert await count(engine, "users") == 2


# ---------- account linking


async def test_google_links_to_an_existing_verified_password_account(
    api: httpx.AsyncClient, google: FakeGoogle, outbox: Outbox, engine: AsyncEngine
) -> None:
    registered = await register(api, "alice@gmail.com")
    await api.post(f"{BASE}/auth/verify-email", json={"token": outbox.last_token()})

    body = (await google_sign_in(api, google)).json()
    assert body["user"]["id"] == registered["user"]["id"]  # same person, same account
    assert body["user"]["has_password"] is True
    assert await count(engine, "users") == 1
    assert await count(engine, "oauth_identities") == 1

    # The original password keeps working: linking is additive for a proven owner.
    assert (await login(api, "alice@gmail.com"))["user"]["id"] == registered["user"]["id"]


async def test_linking_matches_email_case_insensitively(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    registered = await register(api, "Alice@Gmail.com")
    body = (await google_sign_in(api, google, email="ALICE@GMAIL.COM")).json()
    assert body["user"]["id"] == registered["user"]["id"]


async def test_after_linking_the_next_google_sign_in_uses_the_identity(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    registered = await register(api, "alice@gmail.com")
    await google_sign_in(api, google)
    again = (await google_sign_in(api, google)).json()
    assert again["user"]["id"] == registered["user"]["id"]
    assert await count(engine, "oauth_identities") == 1


async def test_account_already_linked_to_another_google_account_is_a_conflict(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    await google_sign_in(api, google, sub="sub-original", email="alice@gmail.com")
    # A different Google account whose (verified) email collides with that NutriBot account.
    response = await google_sign_in(api, google, sub="sub-other", email="alice@gmail.com")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ACCOUNT_LINK_CONFLICT"
    assert await count(engine, "oauth_identities") == 1


async def test_password_registration_cannot_take_over_a_google_account_email(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    await google_sign_in(api, google)
    response = await api.post(
        f"{BASE}/auth/register", json={"email": "alice@gmail.com", "password": PASSWORD}
    )
    assert response.status_code == 409


# ---------- takeover defence


async def test_pre_registered_unverified_password_is_destroyed_when_the_real_owner_signs_in(
    api: httpx.AsyncClient, google: FakeGoogle, outbox: Outbox, engine: AsyncEngine
) -> None:
    """An attacker registers the victim's address (unverified); the victim then uses Google."""
    attacker = await register(api, "victim@gmail.com", password="attacker chosen passphrase")
    attacker_tokens = attacker["tokens"]
    stale_verification = outbox.last_token()
    await api.post(f"{BASE}/auth/forgot-password", json={"email": "victim@gmail.com"})
    stale_reset = outbox.last_token()

    victim = (await google_sign_in(api, google, email="victim@gmail.com", sub="victim-sub")).json()
    assert victim["user"]["id"] == attacker["user"]["id"]  # one account, no duplicate
    assert victim["user"]["is_verified"] is True
    assert victim["user"]["has_password"] is False

    # Everything the attacker held is dead.
    wrong = await api.post(
        f"{BASE}/auth/login",
        json={"email": "victim@gmail.com", "password": "attacker chosen passphrase"},
    )
    assert wrong.status_code == 401
    assert (
        await api.get(f"{BASE}/users/me", headers=bearer(attacker_tokens["access_token"]))
    ).status_code == 401
    assert (
        await api.post(
            f"{BASE}/auth/refresh", json={"refresh_token": attacker_tokens["refresh_token"]}
        )
    ).status_code == 401
    assert (
        await api.post(f"{BASE}/auth/verify-email", json={"token": stale_verification})
    ).status_code == 400
    assert (
        await api.post(
            f"{BASE}/auth/reset-password", json={"token": stale_reset, "new_password": NEW_PASSWORD}
        )
    ).status_code == 400

    # The victim's fresh Google session is unaffected by the cut-off that killed the attacker's.
    fresh = victim["tokens"]["access_token"]
    assert (await api.get(f"{BASE}/users/me", headers=bearer(fresh))).status_code == 200
    async with engine.connect() as connection:
        stored = (await connection.execute(text("SELECT password_hash FROM users"))).scalar_one()
    assert stored is None


# ---------- rejected credentials


async def test_unverified_google_email_is_rejected_and_creates_nothing(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    response = await google_sign_in(api, google, email_verified=False)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "GOOGLE_EMAIL_NOT_VERIFIED"
    assert await count(engine, "users") == 0


async def test_unverified_google_email_cannot_be_used_to_link_onto_someone_elses_account(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    await register(api, "victim@gmail.com")
    response = await google_sign_in(api, google, email="victim@gmail.com", email_verified=False)
    assert response.status_code == 401
    assert await count(engine, "oauth_identities") == 0


@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "another-app.apps.googleusercontent.com"},
        {"iss": "https://evil.example"},
        {"exp": 1_000_000_000},
        {"sub": MISSING},
    ],
)
async def test_invalid_google_tokens_are_rejected_without_side_effects(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine, claims: dict[str, Any]
) -> None:
    response = await google_sign_in(api, google, **claims)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "GOOGLE_TOKEN_INVALID"
    assert await count(engine, "users") == 0


async def test_client_supplied_identity_fields_are_ignored(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    """Only the verified token matters; extra fields claiming another identity change nothing."""
    response = await api.post(
        f"{BASE}/auth/google",
        json={
            "id_token": google.make_id_token(email="real@gmail.com"),
            "email": "admin@evil.example",
            "sub": "someone-else",
            "full_name": "Mallory",
        },
    )
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "real@gmail.com"
    assert response.json()["user"]["full_name"] == "Alice Example"


async def test_token_signed_by_a_foreign_key_is_rejected(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    forged = google.make_id_token(key_name="attacker-key", kid="google-key-1")
    response = await api.post(f"{BASE}/auth/google", json={"id_token": forged})
    assert response.status_code == 401


async def test_nonce_binding_is_enforced_when_the_client_sends_one(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    token = google.make_id_token(nonce="client-nonce-123")
    ok = await api.post(
        f"{BASE}/auth/google", json={"id_token": token, "nonce": "client-nonce-123"}
    )
    assert ok.status_code == 200
    bad = await api.post(
        f"{BASE}/auth/google", json={"id_token": token, "nonce": "other-nonce-123"}
    )
    assert bad.status_code == 401


async def test_malformed_request_bodies_are_422(api: httpx.AsyncClient) -> None:
    assert (await api.post(f"{BASE}/auth/google", json={})).status_code == 422
    assert (await api.post(f"{BASE}/auth/google", json={"id_token": "short"})).status_code == 422


async def test_google_outage_is_503_not_401(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    google.jwks_status = 503
    response = await google_sign_in(api, google)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "GOOGLE_UNAVAILABLE"


async def test_disabled_account_cannot_sign_in_with_google(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    await google_sign_in(api, google)
    async with engine.begin() as connection:
        await connection.execute(text("UPDATE users SET is_active = false"))
    response = await google_sign_in(api, google)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_DISABLED"


async def test_disabled_password_account_is_not_linked_by_google(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    await register(api, "alice@gmail.com")
    async with engine.begin() as connection:
        await connection.execute(text("UPDATE users SET is_active = false"))
    response = await google_sign_in(api, google)
    assert response.status_code == 403
    assert await count(engine, "oauth_identities") == 0


async def test_google_sign_in_is_not_configured_without_a_client_id(
    api: httpx.AsyncClient, google: FakeGoogle, api_app: Any
) -> None:
    api_app.state.google_verifier._settings = api_app.state.settings.model_copy(
        update={"google_client_id": ""}
    )
    response = await google_sign_in(api, google)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "GOOGLE_NOT_CONFIGURED"


# ---------- races


async def test_simultaneous_first_sign_ins_create_exactly_one_account(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    token = google.make_id_token()
    results = await asyncio.gather(
        *[api.post(f"{BASE}/auth/google", json={"id_token": token}) for _ in range(6)]
    )
    assert [r.status_code for r in results] == [200] * 6
    assert len({r.json()["user"]["id"] for r in results}) == 1
    assert await count(engine, "users") == 1
    assert await count(engine, "oauth_identities") == 1


# ---------- password interplay


async def test_google_only_users_have_no_password_and_it_can_be_added_via_email_reset(
    api: httpx.AsyncClient, google: FakeGoogle, outbox: Outbox
) -> None:
    tokens = (await google_sign_in(api, google)).json()["tokens"]

    no_password = await api.post(
        f"{BASE}/auth/login", json={"email": "alice@gmail.com", "password": PASSWORD}
    )
    unknown = await api.post(
        f"{BASE}/auth/login", json={"email": "nobody@gmail.com", "password": PASSWORD}
    )
    assert no_password.status_code == unknown.status_code == 401
    assert no_password.json()["error"] == {
        **unknown.json()["error"],
        "request_id": no_password.json()["error"]["request_id"],
    }  # indistinguishable from an unknown account

    change = await api.post(
        f"{BASE}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=bearer(tokens["access_token"]),
    )
    assert change.status_code == 400 and change.json()["error"]["code"] == "PASSWORD_NOT_SET"

    # Setting a first password requires proving control of the inbox, not just holding a token.
    await api.post(f"{BASE}/auth/forgot-password", json={"email": "alice@gmail.com"})
    reset = await api.post(
        f"{BASE}/auth/reset-password",
        json={"token": outbox.last_token(), "new_password": NEW_PASSWORD},
    )
    assert reset.status_code == 200
    assert (await login(api, "alice@gmail.com", NEW_PASSWORD))["user"]["has_password"] is True
    assert (await google_sign_in(api, google)).status_code == 200  # both methods now work


# ---------- redirect flow


async def start_flow(api: httpx.AsyncClient) -> tuple[dict[str, str], str]:
    """Hit /login and return (authorization params, state cookie value)."""
    response = await api.get(f"{BASE}/auth/google/login")
    assert response.status_code == 302
    location = urlparse(response.headers["location"])
    params = {k: v[0] for k, v in parse_qs(location.query).items()}
    cookie = response.cookies.get(STATE_COOKIE)
    assert cookie is not None
    api.cookies.clear()  # tests send the cookie explicitly so each case controls it
    return params, cookie


def callback(api: httpx.AsyncClient, *, code: str, state: str, cookie: str | None) -> Any:
    headers = {"Cookie": f"{STATE_COOKIE}={cookie}"} if cookie is not None else {}
    return api.get(
        f"{BASE}/auth/google/callback", params={"code": code, "state": state}, headers=headers
    )


async def test_login_redirects_to_google_with_pkce_state_and_nonce(
    api: httpx.AsyncClient,
) -> None:
    response = await api.get(f"{BASE}/auth/google/login")
    assert response.status_code == 302
    assert response.headers["cache-control"] == "no-store"
    location = urlparse(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == (
        "https://accounts.google.com/o/oauth2/v2/auth"
    )
    q = {k: v[0] for k, v in parse_qs(location.query).items()}
    assert q["client_id"] == GOOGLE_CLIENT_ID
    assert q["redirect_uri"] == GOOGLE_REDIRECT_URI
    assert q["response_type"] == "code"
    assert q["scope"] == "openid email profile"
    assert q["code_challenge_method"] == "S256"
    assert len(q["state"]) >= 32 and len(q["nonce"]) >= 32 and len(q["code_challenge"]) >= 43
    assert "client_secret" not in response.headers["location"]

    set_cookie = response.headers["set-cookie"].lower()
    assert f"{STATE_COOKIE}={q['state']}".lower() in set_cookie
    assert "httponly" in set_cookie and "samesite=lax" in set_cookie
    assert "path=/api/v1/auth/google" in set_cookie

    redis = Redis.from_url(TEST_REDIS_URL)
    try:
        stored = json.loads(await redis.get(f"oauth:google:state:{q['state']}"))
        assert set(stored) == {"nonce", "verifier"} and stored["nonce"] == q["nonce"]
        assert 0 < await redis.ttl(f"oauth:google:state:{q['state']}") <= 600
    finally:
        await redis.aclose()


async def test_each_login_attempt_gets_fresh_secrets(api: httpx.AsyncClient) -> None:
    first, _ = await start_flow(api)
    second, _ = await start_flow(api)
    for key in ("state", "nonce", "code_challenge"):
        assert first[key] != second[key]


async def test_full_redirect_flow_signs_the_user_in(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    params, cookie = await start_flow(api)
    code = google.issue_code(nonce=params["nonce"], code_challenge=params["code_challenge"])

    response = await callback(api, code=code, state=params["state"], cookie=cookie)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user"]["email"] == "alice@gmail.com"
    assert (
        await api.get(f"{BASE}/users/me", headers=bearer(body["tokens"]["access_token"]))
    ).status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert f"{STATE_COOKIE}=" in response.headers["set-cookie"]  # cookie cleared

    exchanged = google.token_requests[0]
    assert exchanged["client_secret"] == "g-secret"  # the secret is used server-to-server only
    assert exchanged["redirect_uri"] == GOOGLE_REDIRECT_URI
    assert exchanged["code_verifier"] and exchanged["code"] == code
    assert await count(engine, "users") == 1


async def test_state_is_single_use(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    params, cookie = await start_flow(api)
    code = google.issue_code(nonce=params["nonce"], code_challenge=params["code_challenge"])
    assert (await callback(api, code=code, state=params["state"], cookie=cookie)).status_code == 200

    replay_code = google.issue_code(nonce=params["nonce"], code_challenge=params["code_challenge"])
    replay = await callback(api, code=replay_code, state=params["state"], cookie=cookie)
    assert replay.status_code == 400
    assert replay.json()["error"]["code"] == "OAUTH_STATE_INVALID"


async def test_callback_without_the_browser_cookie_is_rejected(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    """Login-CSRF defence: a code/state pair from someone else's flow can't sign this browser in."""
    params, _ = await start_flow(api)
    code = google.issue_code(nonce=params["nonce"], code_challenge=params["code_challenge"])
    response = await callback(api, code=code, state=params["state"], cookie=None)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "OAUTH_STATE_INVALID"
    assert google.token_requests == []  # we never even contacted Google's token endpoint
    assert await count(engine, "users") == 0


async def test_callback_with_a_mismatching_cookie_is_rejected(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    params, _ = await start_flow(api)
    _, other_cookie = await start_flow(api)
    code = google.issue_code(nonce=params["nonce"], code_challenge=params["code_challenge"])
    response = await callback(api, code=code, state=params["state"], cookie=other_cookie)
    assert response.status_code == 400


async def test_callback_with_a_state_we_never_issued_is_rejected(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    forged = "f" * 43
    response = await callback(api, code="whatever", state=forged, cookie=forged)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "OAUTH_STATE_INVALID"


async def test_callback_missing_parameters_is_400(api: httpx.AsyncClient) -> None:
    assert (await api.get(f"{BASE}/auth/google/callback")).status_code == 400
    assert (await api.get(f"{BASE}/auth/google/callback", params={"code": "x"})).status_code == 400


async def test_user_denying_consent_is_a_clean_400(api: httpx.AsyncClient) -> None:
    response = await api.get(f"{BASE}/auth/google/callback", params={"error": "access_denied"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "GOOGLE_AUTH_DENIED"


async def test_a_code_bound_to_a_different_pkce_challenge_is_refused_by_google(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    params, cookie = await start_flow(api)
    code = google.issue_code(nonce=params["nonce"], code_challenge="a-challenge-from-another-flow")
    response = await callback(api, code=code, state=params["state"], cookie=cookie)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "GOOGLE_TOKEN_INVALID"
    assert "SECRET-DETAIL" not in response.text  # Google's error body is never echoed
    assert await count(engine, "users") == 0


async def test_an_id_token_with_the_wrong_nonce_is_rejected_in_the_redirect_flow(
    api: httpx.AsyncClient, google: FakeGoogle, engine: AsyncEngine
) -> None:
    params, cookie = await start_flow(api)
    code = google.issue_code(nonce="not-the-nonce-we-sent", code_challenge=params["code_challenge"])
    # The fake signs `nonce` from the grant; make the grant's nonce disagree with the stored one.
    response = await callback(api, code=code, state=params["state"], cookie=cookie)
    assert response.status_code == 401
    assert await count(engine, "users") == 0


async def test_token_endpoint_outage_is_503(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    params, cookie = await start_flow(api)
    code = google.issue_code(nonce=params["nonce"], code_challenge=params["code_challenge"])
    google.token_status_override = 502
    response = await callback(api, code=code, state=params["state"], cookie=cookie)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "GOOGLE_UNAVAILABLE"


async def test_redirect_flow_is_unavailable_without_a_client_secret(
    api: httpx.AsyncClient, api_app: Any
) -> None:
    api_app.state.settings = api_app.state.settings.model_copy(
        update={"google_client_secret": SecretStr("")}
    )
    response = await api.get(f"{BASE}/auth/google/login")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "GOOGLE_NOT_CONFIGURED"


async def test_redirect_flow_links_by_verified_email_like_the_token_flow(
    api: httpx.AsyncClient, google: FakeGoogle, outbox: Outbox
) -> None:
    registered = await register(api, "alice@gmail.com")
    await api.post(f"{BASE}/auth/verify-email", json={"token": outbox.last_token()})
    params, cookie = await start_flow(api)
    code = google.issue_code(nonce=params["nonce"], code_challenge=params["code_challenge"])
    body = (await callback(api, code=code, state=params["state"], cookie=cookie)).json()
    assert body["user"]["id"] == registered["user"]["id"]


# ---------- rate limit & logs


@pytest.fixture
def limited() -> dict[str, object]:
    return {"rate_limit_enabled": True}


async def test_google_endpoints_are_rate_limited(
    api: httpx.AsyncClient, api_app: Any, google: FakeGoogle
) -> None:
    api_app.state.rate_limiter._enabled = True
    statuses = [
        (await google_sign_in(api, google, email_verified=False)).status_code for _ in range(22)
    ]
    assert statuses[:20] == [401] * 20
    assert statuses[20:] == [429, 429]


async def test_google_credentials_never_reach_the_logs(
    capsys: pytest.CaptureFixture[str], api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    id_token = google.make_id_token()
    await api.post(f"{BASE}/auth/google", json={"id_token": id_token})
    await api.post(f"{BASE}/auth/google", json={"id_token": id_token[:-5] + "XXXXX"})  # rejected

    params, cookie = await start_flow(api)
    code = google.issue_code(nonce=params["nonce"], code_challenge=params["code_challenge"])
    await callback(api, code=code, state=params["state"], cookie=cookie)
    google.token_requests.clear()

    captured = capsys.readouterr()
    logs = captured.out + captured.err
    assert "auth.google.success" in logs
    assert "/auth/google/callback?" not in logs  # access log records paths, never query strings
    for secret in (id_token, "g-secret", code, params["state"], params["nonce"], cookie):
        assert secret not in logs
