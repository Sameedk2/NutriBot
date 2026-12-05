"""Cryptographic primitives: password hashing, JWT access tokens, opaque token helpers.

Nothing here touches the database or Redis; persistence lives in the services/repositories.
"""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.utils.helpers import utc_now

ACCESS_TOKEN_TYPE = "access"  # noqa: S105 - claim value, not a credential


class InvalidTokenError(Exception):
    """The JWT is malformed, forged, wrongly typed, or missing required claims."""


class ExpiredTokenError(InvalidTokenError):
    """The JWT was valid but has expired."""


# --------------------------------------------------------------------------- passwords


class PasswordService:
    """Argon2id hashing. CPU-heavy work is pushed to a thread so the event loop stays free."""

    def __init__(self, *, memory_kib: int, time_cost: int, parallelism: int) -> None:
        self._hasher = PasswordHasher(
            memory_cost=memory_kib, time_cost=time_cost, parallelism=parallelism
        )
        # Verified against when the account does not exist, so response time doesn't reveal it.
        self._dummy_hash = self._hasher.hash(secrets.token_urlsafe(16))

    @classmethod
    def from_settings(cls, settings: Settings) -> "PasswordService":
        return cls(
            memory_kib=settings.argon2_memory_kib,
            time_cost=settings.argon2_time_cost,
            parallelism=settings.argon2_parallelism,
        )

    async def hash(self, password: str) -> str:
        return await run_in_threadpool(self._hasher.hash, password)

    async def verify(self, password_hash: str, password: str) -> bool:
        return await run_in_threadpool(self._verify, password_hash, password)

    async def burn_time(self, password: str) -> None:
        """Spend the cost of one verification (used for unknown accounts)."""
        await run_in_threadpool(self._verify, self._dummy_hash, password)

    def needs_rehash(self, password_hash: str) -> bool:
        return self._hasher.check_needs_rehash(password_hash)

    def _verify(self, password_hash: str, password: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False


# --------------------------------------------------------------------------- JWT access tokens


@dataclass(frozen=True, slots=True)
class AccessClaims:
    user_id: uuid.UUID
    jti: str
    issued_at_ms: int
    expires_at: datetime


def create_access_token(
    settings: Settings, user_id: uuid.UUID, *, now: datetime | None = None
) -> tuple[str, AccessClaims]:
    issued = now or utc_now()
    expires = issued + timedelta(minutes=settings.jwt_access_token_expire_minutes)
    jti = uuid.uuid4().hex
    issued_ms = int(issued.timestamp() * 1000)
    payload = {
        "sub": str(user_id),
        "jti": jti,
        "type": ACCESS_TOKEN_TYPE,
        "iat": int(issued.timestamp()),
        # Millisecond precision lets "revoke everything issued before X" be exact.
        "iat_ms": issued_ms,
        "exp": int(expires.timestamp()),
    }
    token = jwt.encode(
        payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )
    return token, AccessClaims(user_id, jti, issued_ms, expires)


def decode_access_token(settings: Settings, token: str) -> AccessClaims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],  # pinned: rejects alg=none and key confusion
            options={"require": ["exp", "iat", "sub", "jti"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise ExpiredTokenError("Access token has expired") from exc
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Access token is invalid") from exc

    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise InvalidTokenError("Wrong token type")
    try:
        user_id = uuid.UUID(str(payload["sub"]))
        issued_ms = int(payload["iat_ms"])
        jti = str(payload["jti"])
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=utc_now().tzinfo)
    except (KeyError, ValueError, TypeError) as exc:
        raise InvalidTokenError("Access token claims are malformed") from exc
    return AccessClaims(user_id, jti, issued_ms, expires_at)


# --------------------------------------------------------------------------- opaque tokens


def generate_opaque_token() -> str:
    """256+ bits of randomness, URL-safe. Only the SHA-256 hash is ever stored."""
    return secrets.token_urlsafe(48)


def hash_opaque_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())
