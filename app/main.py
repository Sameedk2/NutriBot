"""Application factory. Wiring only; no business logic lives here.

Run with: ``uvicorn app.main:create_app --factory``
(no import-time app instance, so importing this module never requires configuration).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health
from app.api.v1.router import api_router as api_v1_router
from app.core.client_ip import parse_networks
from app.core.config import Settings, get_settings
from app.core.database import build_engine, build_session_factory
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.core.rate_limit import RateLimiter
from app.core.redis import build_redis
from app.core.security import PasswordService
from app.core.security_middleware import (
    BodySizeLimitMiddleware,
    HostCheckMiddleware,
    SecurityHeadersMiddleware,
)
from app.services.email_backends import build_email_backend
from app.services.email_service import build_email_dispatcher
from app.services.google_oauth import GoogleTokenVerifier

logger = get_logger(__name__)

API_DESCRIPTION = """
NutriBot backend: nutrition, meal, exercise and weight tracking.

All business endpoints live under `/api/v1`. Authenticate with a bearer access token
(`Authorization: Bearer <token>`). Errors use a consistent envelope:
`{"error": {"code", "message", "details", "request_id"}}`.
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    engine = build_engine(settings)
    app.state.engine = engine
    app.state.session_factory = build_session_factory(engine)
    app.state.redis = build_redis(settings)
    app.state.http_client = httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=3.0))
    app.state.google_verifier = GoogleTokenVerifier(settings, app.state.http_client)
    app.state.password_service = PasswordService.from_settings(settings)
    app.state.rate_limiter = RateLimiter(app.state.redis, enabled=settings.rate_limit_enabled)
    app.state.email_dispatcher = build_email_dispatcher(settings, build_email_backend(settings))
    logger.info("app.startup", env=settings.app_env.value, version=settings.app_version)
    try:
        yield
    finally:
        await app.state.http_client.aclose()
        await app.state.redis.aclose()
        await engine.dispose()
        logger.info("app.shutdown")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json_logs=not settings.is_development)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=API_DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    app.state.trusted_networks = parse_networks(settings.trusted_proxies)

    # Added last = outermost. Order, outer to inner: request context (IDs, access log),
    # security headers, Host check, CORS, body size limit, then the app. Early rejections
    # (bad Host, 413) therefore still carry request IDs and security headers.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_body_bytes)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
            expose_headers=["X-Request-ID"],
        )
    if settings.allowed_hosts:
        app.add_middleware(HostCheckMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.is_production)
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(api_v1_router)
    return app
