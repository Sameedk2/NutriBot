import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.rate_limit import RateLimiter
from app.core.security_middleware import HostCheckMiddleware


class _DownRedis:
    def pipeline(self) -> "_DownRedis":
        raise RedisConnectionError("down")

    async def get(self, _key: str) -> None:
        raise RedisConnectionError("down")

    async def delete(self, _key: str) -> None:
        raise RedisConnectionError("down")


def _checker(*hosts: str) -> HostCheckMiddleware:
    async def app(*_: object) -> None:  # pragma: no cover - never called here
        return None

    return HostCheckMiddleware(app, allowed_hosts=hosts)


@pytest.mark.parametrize(
    ("host", "ok"),
    [
        ("api.example.com", True),
        ("API.Example.com:8443", True),
        ("evil.com", False),
        ("api.example.com.evil.com", False),
        ("x.api.example.com", False),
        ("a.example.org", True),
        ("example.org", False),  # a *.example.org pattern needs a subdomain
        ("evilexample.org", False),
        ("[::1]:8000", True),
        ("[::2]", False),
        ("", False),
    ],
)
def test_host_matching(host: str, ok: bool) -> None:
    checker = _checker("api.example.com", "*.example.org", "[::1]")
    assert checker._allowed(host) is ok


async def test_login_throttle_helpers_fail_open_when_redis_is_down() -> None:
    limiter = RateLimiter(_DownRedis(), enabled=True)  # type: ignore[arg-type]
    assert await limiter.blocked_for("s", "k", limit=1) is None
    await limiter.record_failure("s", "k", window_seconds=60)
    await limiter.reset("s", "k")


async def test_disabled_limiter_is_a_no_op() -> None:
    limiter = RateLimiter(_DownRedis(), enabled=False)  # type: ignore[arg-type]
    assert await limiter.blocked_for("s", "k", limit=1) is None
    await limiter.record_failure("s", "k", window_seconds=60)
    await limiter.reset("s", "k")
