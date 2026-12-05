"""Liveness/readiness probes. Mounted at the root (not versioned) so orchestrators can find them."""

import asyncio
from typing import Any

from fastapi import APIRouter
from sqlalchemy import text

from app.api.dependencies import DbSession, RedisDep
from app.core.exceptions import ServiceUnavailableError
from app.core.logging import get_logger
from app.schemas.common import ErrorResponse, HealthResponse

logger = get_logger(__name__)

router = APIRouter(tags=["health"])

_PROBE_TIMEOUT_SECONDS = 3.0
_UNAVAILABLE: dict[int | str, dict[str, Any]] = {
    503: {"model": ErrorResponse, "description": "Dependency unavailable"}
}


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
async def health() -> HealthResponse:
    """Returns 200 if the process is up. Does not touch any dependency."""
    return HealthResponse()


@router.get(
    "/health/db",
    response_model=HealthResponse,
    responses=_UNAVAILABLE,
    summary="Database connectivity probe",
)
async def health_db(session: DbSession) -> HealthResponse:
    """Runs ``SELECT 1`` against PostgreSQL; 503 if the database cannot be reached."""
    try:
        await asyncio.wait_for(session.execute(text("SELECT 1")), _PROBE_TIMEOUT_SECONDS)
    except Exception as exc:
        logger.warning("health.db_unavailable", error_type=type(exc).__name__)
        raise ServiceUnavailableError(
            "Database is unavailable", code="DATABASE_UNAVAILABLE"
        ) from exc
    return HealthResponse()


@router.get(
    "/health/redis",
    response_model=HealthResponse,
    responses=_UNAVAILABLE,
    summary="Redis connectivity probe",
)
async def health_redis(redis: RedisDep) -> HealthResponse:
    """Pings Redis; 503 if it cannot be reached."""
    try:
        await asyncio.wait_for(redis.ping(), _PROBE_TIMEOUT_SECONDS)
    except Exception as exc:
        logger.warning("health.redis_unavailable", error_type=type(exc).__name__)
        raise ServiceUnavailableError("Redis is unavailable", code="REDIS_UNAVAILABLE") from exc
    return HealthResponse()
