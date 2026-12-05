"""Helpers for documenting error responses in the OpenAPI schema."""

from typing import Any

from app.schemas.common import ErrorResponse

_DESCRIPTIONS = {
    400: "Bad request / business rule violated",
    401: "Not authenticated or invalid token",
    403: "Forbidden",
    404: "Not found",
    422: "Validation failed or business rule violated",
    409: "Conflict",
    429: "Rate limit exceeded",
    503: "Dependency unavailable or feature not configured",
}


def errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    return {c: {"model": ErrorResponse, "description": _DESCRIPTIONS[c]} for c in codes}
