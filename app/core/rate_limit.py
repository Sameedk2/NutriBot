"""Fixed-window rate limiting backed by Redis."""

import hashlib
from collections.abc import Awaitable, Callable

from fastapi import Request
from redis.asyncio import Redis

from app.core.client_ip import FORWARDED_FOR, resolve_client_ip
from app.core.exceptions import RateLimitedError
from app.core.logging import get_logger

logger = get_logger(__name__)


def client_key(request: Request) -> str:
    """Client IP, honouring X-Forwarded-For only from configured trusted proxies."""
    trusted = getattr(request.app.state, "trusted_networks", ())
    peer = request.client.host if request.client else None
    return resolve_client_ip(peer, request.headers.get(FORWARDED_FOR), trusted)


def hashed_key(value: str) -> str:
    """Keep PII (e.g. emails) out of Redis keys."""
    return hashlib.sha256(value.lower().encode()).hexdigest()[:32]


class RateLimiter:
    def __init__(self, redis: Redis, *, enabled: bool = True) -> None:
        self._redis = redis
        self._enabled = enabled

    async def hit(self, scope: str, identifier: str, *, limit: int, window_seconds: int) -> None:
        """Count one request; raise ``RateLimitedError`` once ``limit`` is exceeded.

        Fails *open* if Redis is unreachable: an outage must not lock every user out of
        logging in. (Token validation, in contrast, fails closed.)
        """
        if not self._enabled:
            return
        key = f"rl:{scope}:{identifier}"
        try:
            pipe = self._redis.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            pipe.ttl(key)
            count, _, ttl = await pipe.execute()
        except Exception as exc:
            logger.warning("rate_limit.redis_unavailable", scope=scope, error=type(exc).__name__)
            return
        if count > limit:
            retry_after = max(int(ttl), 1)
            logger.warning("rate_limit.exceeded", scope=scope)
            raise RateLimitedError(
                "Too many requests. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

    async def blocked_for(self, scope: str, identifier: str, *, limit: int) -> int | None:
        """Seconds left if ``identifier`` already has ``limit`` recorded failures, else None.

        Read-only. Fails open on a Redis outage (see ``hit``).
        """
        if not self._enabled:
            return None
        key = f"rl:{scope}:{identifier}"
        try:
            count = await self._redis.get(key)
            if count is None or int(count) < limit:
                return None
            return max(int(await self._redis.ttl(key)), 1)
        except Exception as exc:
            logger.warning("rate_limit.redis_unavailable", scope=scope, error=type(exc).__name__)
            return None

    async def record_failure(self, scope: str, identifier: str, *, window_seconds: int) -> None:
        """Count one failure (fixed window started by the first failure)."""
        if not self._enabled:
            return
        key = f"rl:{scope}:{identifier}"
        try:
            pipe = self._redis.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            await pipe.execute()
        except Exception as exc:
            logger.warning("rate_limit.redis_unavailable", scope=scope, error=type(exc).__name__)

    async def reset(self, scope: str, identifier: str) -> None:
        if not self._enabled:
            return
        try:
            await self._redis.delete(f"rl:{scope}:{identifier}")
        except Exception as exc:
            logger.warning("rate_limit.redis_unavailable", scope=scope, error=type(exc).__name__)


def ip_rate_limit(
    scope: str, *, limit: int, window_seconds: int
) -> Callable[[Request], Awaitable[None]]:
    """Build a FastAPI dependency limiting a route per client IP."""

    async def dependency(request: Request) -> None:
        limiter: RateLimiter = request.app.state.rate_limiter
        await limiter.hit(scope, client_key(request), limit=limit, window_seconds=window_seconds)

    return dependency
