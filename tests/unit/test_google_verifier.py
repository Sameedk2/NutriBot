"""Google ID-token verification: every way a token can be wrong must be rejected."""

import types
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.services import google_oauth
from app.services.google_oauth import (
    GoogleEmailNotVerifiedError,
    GoogleNotConfiguredError,
    GoogleTokenVerifier,
    GoogleUnavailableError,
    InvalidGoogleCredentialError,
)
from tests.fake_google import MISSING, FakeGoogle

CLIENT_ID = "nutribot-test.apps.googleusercontent.com"


def make_settings(**overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        app_env="testing",
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="redis://localhost:6379/0",
        **{"google_client_id": CLIENT_ID, **overrides},
    )


@pytest.fixture
def google() -> FakeGoogle:
    return FakeGoogle(CLIENT_ID)


@pytest.fixture
def verifier(google: FakeGoogle) -> GoogleTokenVerifier:
    return GoogleTokenVerifier(make_settings(), google.http_client())


async def test_valid_token_yields_a_normalised_identity(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    identity = await verifier.verify(google.make_id_token(email="Alice@GMAIL.com", sub="abc-123"))
    assert identity.subject == "abc-123"
    assert identity.email == "alice@gmail.com"
    assert identity.full_name == "Alice Example"
    assert identity.picture is not None


async def test_the_bare_accounts_google_com_issuer_is_also_accepted(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    assert await verifier.verify(google.make_id_token(iss="accounts.google.com"))


async def test_string_true_for_email_verified_is_accepted(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    assert await verifier.verify(google.make_id_token(email_verified="true"))


@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "someone-elses-app.apps.googleusercontent.com"},  # token minted for another app
        {"iss": "https://evil.example"},
        {"iss": "https://accounts.google.com.evil.example"},
        {"exp": 1_000_000_000},  # expired long ago
        {"sub": MISSING},
        {"sub": ""},
        {"email": MISSING},
        {"email": ""},
        {"exp": MISSING},
        {"iat": MISSING},
        {"aud": MISSING},
        {"iss": MISSING},
    ],
)
async def test_bad_or_missing_claims_are_rejected(
    verifier: GoogleTokenVerifier, google: FakeGoogle, claims: dict[str, Any]
) -> None:
    with pytest.raises(InvalidGoogleCredentialError):
        await verifier.verify(google.make_id_token(**claims))


@pytest.mark.parametrize("value", [False, "false", None, MISSING, 1, "yes"])
async def test_unverified_email_is_rejected(
    verifier: GoogleTokenVerifier, google: FakeGoogle, value: Any
) -> None:
    with pytest.raises(GoogleEmailNotVerifiedError):
        await verifier.verify(google.make_id_token(email_verified=value))


async def test_token_signed_by_an_unpublished_key_is_rejected(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    forged = google.make_id_token(
        key_name="attacker-key", kid="google-key-1"
    )  # right kid, wrong key
    with pytest.raises(InvalidGoogleCredentialError):
        await verifier.verify(forged)


async def test_hs256_key_confusion_attack_is_rejected(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    with pytest.raises(InvalidGoogleCredentialError):
        await verifier.verify(google.make_hs256_confusion_token())


async def test_unsigned_alg_none_token_is_rejected(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    import jwt

    token = jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": CLIENT_ID,
            "sub": "x",
            "email": "a@gmail.com",
            "email_verified": True,
            "iat": 1,
            "exp": 4102444800,
        },
        key="",
        algorithm="none",
        headers={"kid": "google-key-1"},
    )
    with pytest.raises(InvalidGoogleCredentialError):
        await verifier.verify(token)


@pytest.mark.parametrize("garbage", ["", "not-a-jwt", "a.b.c", "x" * 500])
async def test_garbage_is_rejected(verifier: GoogleTokenVerifier, garbage: str) -> None:
    with pytest.raises(InvalidGoogleCredentialError):
        await verifier.verify(garbage)


async def test_token_without_a_kid_is_rejected(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    import jwt

    from tests.fake_google import private_key

    token = jwt.encode(
        {"sub": "x", "exp": 4102444800}, private_key("google-key-1"), algorithm="RS256"
    )
    with pytest.raises(InvalidGoogleCredentialError):
        await verifier.verify(token)


# ------------------------------------------------------------------------------ nonce


async def test_nonce_must_match_when_one_is_expected(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    token = google.make_id_token(nonce="n-0123456789")
    assert await verifier.verify(token, expected_nonce="n-0123456789")
    with pytest.raises(InvalidGoogleCredentialError):
        await verifier.verify(token, expected_nonce="different-nonce")


async def test_missing_nonce_claim_fails_when_one_is_expected(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    with pytest.raises(InvalidGoogleCredentialError):
        await verifier.verify(google.make_id_token(), expected_nonce="n-0123456789")


# ------------------------------------------------------------------------------ key management


async def test_signing_keys_are_cached_between_verifications(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    for _ in range(5):
        await verifier.verify(google.make_id_token())
    assert google.jwks_requests == 1


async def test_unknown_key_ids_cannot_make_us_hammer_google(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    await verifier.verify(google.make_id_token())
    for index in range(10):
        with pytest.raises(InvalidGoogleCredentialError):
            await verifier.verify(google.make_id_token(kid=f"made-up-{index}"))
    assert google.jwks_requests == 1  # refetch is rate-limited


async def test_key_rotation_is_picked_up_after_the_refetch_window(
    google: FakeGoogle, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = [1000.0]
    monkeypatch.setattr(google_oauth, "time", types.SimpleNamespace(monotonic=lambda: clock[0]))
    verifier = GoogleTokenVerifier(make_settings(), google.http_client())
    await verifier.verify(google.make_id_token())

    google.published.add("google-key-2")  # Google rotates in a new key
    rotated = google.make_id_token(key_name="google-key-2")
    with pytest.raises(InvalidGoogleCredentialError):  # inside the window: no refetch yet
        await verifier.verify(rotated)

    clock[0] += 61
    assert await verifier.verify(rotated)
    assert google.jwks_requests == 2


async def test_keys_are_refreshed_after_the_ttl(
    google: FakeGoogle, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = [1000.0]
    monkeypatch.setattr(google_oauth, "time", types.SimpleNamespace(monotonic=lambda: clock[0]))
    verifier = GoogleTokenVerifier(make_settings(), google.http_client())
    await verifier.verify(google.make_id_token())
    clock[0] += 3601
    await verifier.verify(google.make_id_token())
    assert google.jwks_requests == 2


@pytest.mark.parametrize("status", [500, 503, 404])
async def test_jwks_outage_is_reported_as_unavailable_not_as_a_bad_token(
    verifier: GoogleTokenVerifier, google: FakeGoogle, status: int
) -> None:
    google.jwks_status = status
    with pytest.raises(GoogleUnavailableError):
        await verifier.verify(google.make_id_token())


async def test_network_failure_fetching_keys_is_reported_as_unavailable() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    client = httpx.AsyncClient(transport=httpx.MockTransport(boom))
    verifier = GoogleTokenVerifier(make_settings(), client)
    google = FakeGoogle(CLIENT_ID)
    with pytest.raises(GoogleUnavailableError):
        await verifier.verify(google.make_id_token())


async def test_malformed_jwks_is_reported_as_unavailable(google: FakeGoogle) -> None:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"unexpected": 1}))
    )
    with pytest.raises(GoogleUnavailableError):
        await GoogleTokenVerifier(make_settings(), client).verify(google.make_id_token())


async def test_not_configured_is_a_clear_503_not_a_crash(google: FakeGoogle) -> None:
    verifier = GoogleTokenVerifier(make_settings(google_client_id=""), google.http_client())
    with pytest.raises(GoogleNotConfiguredError):
        await verifier.verify(google.make_id_token())


async def test_overlong_profile_fields_are_truncated(
    verifier: GoogleTokenVerifier, google: FakeGoogle
) -> None:
    identity = await verifier.verify(
        google.make_id_token(name="N" * 500, picture="http://x/" + "p" * 5000)
    )
    assert identity.full_name is not None and len(identity.full_name) == 200
    assert identity.picture is not None and len(identity.picture) == 2048
