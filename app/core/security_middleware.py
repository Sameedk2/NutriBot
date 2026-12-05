"""Pure-ASGI hardening middleware: security headers, request size limit, Host allow-list."""

import json
from collections.abc import Iterable

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

DOC_PATHS = frozenset({"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"})
HEALTH_PATHS = frozenset({"/health", "/health/db", "/health/redis"})
_REQUEST_ID_KEY = "request_id"


def _request_id(scope: Scope) -> str | None:
    value = scope.get("state", {}).get(_REQUEST_ID_KEY)
    return value if isinstance(value, str) else None


async def _send_error(
    scope: Scope, send: Send, *, status: int, code: str, message: str, extra: dict[str, str]
) -> None:
    """Send the standard error envelope without going through FastAPI."""
    request_id = _request_id(scope)
    body = json.dumps(
        {"error": {"code": code, "message": message, "details": None, "request_id": request_id}}
    ).encode()
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode()),
    ]
    headers.extend((k.lower().encode(), v.encode()) for k, v in extra.items())
    if request_id:
        headers.append((b"x-request-id", request_id.encode()))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class SecurityHeadersMiddleware:
    """Adds defensive response headers. API responses are never cacheable (they carry tokens
    and personal data) and get a lockdown CSP; the interactive docs are exempt from both
    because they load assets from a CDN."""

    def __init__(self, app: ASGIApp, *, hsts: bool) -> None:
        self.app = app
        self._hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_doc = scope["path"] in DOC_PATHS

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
                if "server" in headers:
                    del headers["server"]
                if self._hsts:
                    headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
                if not is_doc:
                    headers["Content-Security-Policy"] = (
                        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
                    )
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodySizeLimitMiddleware:
    """Rejects request bodies over ``max_bytes`` with 413 and the standard error envelope.

    Checks Content-Length up front, and also counts streamed bytes so a chunked body
    without a length cannot slip through.
    """

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self._max = max_bytes

    async def _reject(self, scope: Scope, send: Send) -> None:
        await _send_error(
            scope,
            send,
            status=413,
            code="REQUEST_TOO_LARGE",
            message="Request body is too large",
            extra={"Connection": "close"},
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = Headers(scope=scope).get("content-length")
        if declared is not None:
            try:
                too_big = int(declared) > self._max
            except ValueError:
                too_big = False  # malformed length: the server/app will reject it
            if too_big:
                await self._reject(scope, send)
                return

        received = 0
        exceeded = False
        responded = False

        async def counting_receive() -> Message:
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self._max:
                    exceeded = True
                    # Tell the app the client went away; we substitute the response below.
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal responded
            if exceeded:
                if not responded:
                    responded = True
                    await self._reject(scope, send)
                return
            await send(message)

        await self.app(scope, counting_receive, guarded_send)


class HostCheckMiddleware:
    """Rejects requests whose Host header is not allow-listed (Host-header attacks).

    Entries are exact hostnames (port ignored) or ``*.example.com`` suffix patterns.
    """

    def __init__(self, app: ASGIApp, *, allowed_hosts: Iterable[str]) -> None:
        self.app = app
        hosts = [h.lower() for h in allowed_hosts]
        self._exact = frozenset(h for h in hosts if not h.startswith("*."))
        self._suffixes = tuple(h[1:] for h in hosts if h.startswith("*."))

    def _allowed(self, host: str) -> bool:
        if host.startswith("["):  # IPv6 literal, e.g. [::1]:8000
            name = host[: host.find("]") + 1]
        else:
            name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
        name = name.lower()
        return name in self._exact or any(
            name.endswith(s) and len(name) > len(s) for s in self._suffixes
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        host = Headers(scope=scope).get("host", "")
        # Liveness/readiness probes (Docker healthcheck, load balancers) call by pod/IP address.
        # The health endpoints return nothing sensitive, so they are exempt from the check.
        if scope["type"] == "http" and scope["path"] in HEALTH_PATHS:
            await self.app(scope, receive, send)
            return
        if host and self._allowed(host):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "http":
            await _send_error(
                scope,
                send,
                status=400,
                code="INVALID_HOST",
                message="Invalid host header",
                extra={},
            )
        else:
            await send({"type": "websocket.close", "code": 1008})
