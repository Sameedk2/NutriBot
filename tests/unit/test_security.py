import uuid
from datetime import timedelta

import jwt
import pytest

from app.core.config import Settings
from app.core.security import (
    ExpiredTokenError,
    InvalidTokenError,
    PasswordService,
    constant_time_equals,
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    hash_opaque_token,
)
from app.utils.helpers import utc_now


@pytest.fixture
def passwords() -> PasswordService:
    return PasswordService(memory_kib=8, time_cost=1, parallelism=1)


async def test_password_hash_is_argon2id_salted_and_verifiable(passwords: PasswordService) -> None:
    first = await passwords.hash("correct horse battery")
    second = await passwords.hash("correct horse battery")
    assert first.startswith("$argon2id$")
    assert first != second  # unique salt per hash
    assert await passwords.verify(first, "correct horse battery")
    assert not await passwords.verify(first, "Correct horse battery")


async def test_verify_treats_garbage_hashes_as_a_failed_match(passwords: PasswordService) -> None:
    assert not await passwords.verify("not-a-hash", "whatever")
    assert not await passwords.verify("", "whatever")


async def test_needs_rehash_when_cost_parameters_change(passwords: PasswordService) -> None:
    old = await passwords.hash("correct horse battery")
    stronger = PasswordService(memory_kib=16, time_cost=2, parallelism=1)
    assert stronger.needs_rehash(old)
    assert not passwords.needs_rehash(old)


async def test_burn_time_never_raises(passwords: PasswordService) -> None:
    await passwords.burn_time("anything")


def test_access_token_round_trip(settings: Settings) -> None:
    user_id = uuid.uuid4()
    token, issued = create_access_token(settings, user_id)
    claims = decode_access_token(settings, token)
    assert claims.user_id == user_id
    assert claims.jti == issued.jti
    assert claims.expires_at > utc_now()
    assert claims.expires_at - utc_now() <= timedelta(
        minutes=settings.jwt_access_token_expire_minutes
    )


def test_each_access_token_has_a_unique_jti(settings: Settings) -> None:
    user_id = uuid.uuid4()
    assert (
        create_access_token(settings, user_id)[1].jti
        != create_access_token(settings, user_id)[1].jti
    )


def test_expired_access_token_raises_the_specific_error(settings: Settings) -> None:
    token, _ = create_access_token(settings, uuid.uuid4(), now=utc_now() - timedelta(days=1))
    with pytest.raises(ExpiredTokenError):
        decode_access_token(settings, token)


def test_tampered_access_token_is_rejected(settings: Settings) -> None:
    token, _ = create_access_token(settings, uuid.uuid4())
    header, payload, signature = token.split(".")
    flipped = signature[:-2] + ("AA" if not signature.endswith("AA") else "BB")
    with pytest.raises(InvalidTokenError):
        decode_access_token(settings, f"{header}.{payload}.{flipped}")


def test_token_signed_with_a_different_secret_is_rejected(settings: Settings) -> None:
    forged = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "jti": "j",
            "type": "access",
            "iat": 1,
            "iat_ms": 1000,
            "exp": 4102444800,
        },
        "some-other-secret-that-is-long-enough-123",
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(settings, forged)


@pytest.mark.filterwarnings("ignore:The HMAC key:Warning")  # key must match the server's exactly
def test_a_token_using_a_different_algorithm_is_rejected(settings: Settings) -> None:
    secret = settings.jwt_secret_key.get_secret_value()
    other_alg = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "jti": "j",
            "type": "access",
            "iat": 1,
            "iat_ms": 1000,
            "exp": 4102444800,
        },
        secret,
        algorithm="HS512",  # right key, wrong algorithm: must not be accepted
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(settings, other_alg)


@pytest.mark.parametrize(
    "mutation",
    [
        {"type": "refresh"},  # wrong type
        {"sub": "not-a-uuid"},
        {"iat_ms": "soon"},
    ],
)
def test_wrongly_typed_or_malformed_claims_are_rejected(
    settings: Settings, mutation: dict[str, object]
) -> None:
    claims = {
        "sub": str(uuid.uuid4()),
        "jti": "j",
        "type": "access",
        "iat": 1,
        "iat_ms": 1000,
        "exp": 4102444800,
        **mutation,
    }
    token = jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        decode_access_token(settings, token)


@pytest.mark.parametrize("missing", ["exp", "sub", "jti", "iat"])
def test_required_claims_must_be_present(settings: Settings, missing: str) -> None:
    claims = {
        "sub": str(uuid.uuid4()),
        "jti": "j",
        "type": "access",
        "iat": 1,
        "iat_ms": 1000,
        "exp": 4102444800,
    }
    del claims[missing]
    token = jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        decode_access_token(settings, token)


def test_opaque_tokens_are_long_unique_and_hash_deterministically() -> None:
    first, second = generate_opaque_token(), generate_opaque_token()
    assert first != second
    assert len(first) >= 60
    assert hash_opaque_token(first) == hash_opaque_token(first)
    assert hash_opaque_token(first) != hash_opaque_token(second)
    assert len(hash_opaque_token(first)) == 64
    assert first not in hash_opaque_token(first)


def test_constant_time_equals() -> None:
    assert constant_time_equals("abc", "abc")
    assert not constant_time_equals("abc", "abd")
