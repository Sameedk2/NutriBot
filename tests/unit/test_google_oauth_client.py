"""Failure handling in the redirect-flow client (no database needed)."""

from typing import Any, cast

import httpx
import pytest
from redis.asyncio import Redis

from app.core.config import Settings
from app.services.google_oauth import (
    GoogleNotConfiguredError,
    GoogleOAuthClient,
    GoogleUnavailableError,
    InvalidGoogleCredentialError,
    InvalidOAuthStateError,
)


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "google_client_id": "cid.apps.googleusercontent.com",
        "google_client_secret": "csecret",
        "google_redirect_uri": "http://localhost:3000/cb",
        **overrides,
    }
    return Settings(
        _env_file=None,
        app_env="testing",
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="redis://localhost:6379/0",
        **values,
    )


class MemoryRedis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.data[key] = value

    async def getdel(self, key: str) -> str | None:
        return self.data.pop(key, None)


class DeadRedis:
    async def set(self, *_: Any, **__: Any) -> None:
        raise ConnectionError("down")

    async def getdel(self, *_: Any, **__: Any) -> None:
        raise ConnectionError("down")


def client_with(
    handler: Any, *, redis: Any = None, settings: Settings | None = None
) -> GoogleOAuthClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return GoogleOAuthClient(settings or make_settings(), http, cast(Redis, redis or MemoryRedis()))


def respond(response: httpx.Response) -> Any:
    return lambda request: response


async def test_state_round_trip_and_single_use() -> None:
    oauth = client_with(respond(httpx.Response(200)))
    request = await oauth.begin()
    nonce, verifier = await oauth.consume_state(request.state)
    assert nonce and verifier
    with pytest.raises(InvalidOAuthStateError):
        await oauth.consume_state(request.state)  # already consumed


@pytest.mark.parametrize(
    "overrides",
    [{"google_client_id": ""}, {"google_client_secret": ""}, {"google_redirect_uri": ""}],
)
async def test_redirect_flow_needs_full_configuration(overrides: dict[str, Any]) -> None:
    oauth = client_with(respond(httpx.Response(200)), settings=make_settings(**overrides))
    with pytest.raises(GoogleNotConfiguredError):
        await oauth.begin()
    with pytest.raises(GoogleNotConfiguredError):
        await oauth.exchange_code("code", "verifier")


async def test_redis_outage_when_starting_or_finishing_the_flow_is_unavailable() -> None:
    oauth = client_with(respond(httpx.Response(200)), redis=DeadRedis())
    with pytest.raises(GoogleUnavailableError):
        await oauth.begin()
    with pytest.raises(GoogleUnavailableError):
        await oauth.consume_state("any-state")


async def test_unreachable_token_endpoint_is_unavailable() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow")

    with pytest.raises(GoogleUnavailableError):
        await client_with(boom).exchange_code("code", "verifier")


@pytest.mark.parametrize("status", [500, 502, 503])
async def test_token_endpoint_server_errors_are_unavailable(status: int) -> None:
    with pytest.raises(GoogleUnavailableError):
        await client_with(respond(httpx.Response(status))).exchange_code("c", "v")


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(400, json={"error": "invalid_grant"}),
        httpx.Response(401, text="<html>not json</html>"),
        httpx.Response(400, json={"error": ["weird"]}),
        httpx.Response(200, json={"access_token": "only"}),  # no id_token
        httpx.Response(200, json={"id_token": 12345}),
        httpx.Response(200, text="not json at all"),
    ],
)
async def test_bad_token_responses_are_invalid_credentials(response: httpx.Response) -> None:
    with pytest.raises(InvalidGoogleCredentialError):
        await client_with(respond(response)).exchange_code("c", "v")


async def test_successful_exchange_returns_the_id_token_and_sends_pkce_and_secret() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id_token": "header.payload.sig"})

    assert await client_with(handler).exchange_code("the-code", "the-verifier") == (
        "header.payload.sig"
    )
    body = seen[0].content.decode()
    assert "code_verifier=the-verifier" in body and "client_secret=csecret" in body
    assert "grant_type=authorization_code" in body
