"""Version 1 of the public API. Feature routers are registered here phase by phase."""

from fastapi import APIRouter, Depends, Request

from app.api.v1 import (
    auth,
    dashboard,
    exercise,
    foods,
    google_auth,
    meals,
    profiles,
    summary,
    users,
    water,
    weight,
)
from app.core.rate_limit import client_key

# Coarse per-IP flood guard over the whole API. The limit is read from settings per request
# so it follows the app's configuration rather than import-time state.


async def _api_flood_guard(request: Request) -> None:
    settings = request.app.state.settings
    await request.app.state.rate_limiter.hit(
        "api", client_key(request), limit=settings.api_rate_limit_per_minute, window_seconds=60
    )


api_router = APIRouter(prefix="/api/v1", dependencies=[Depends(_api_flood_guard)])
api_router.include_router(auth.router)
api_router.include_router(google_auth.router)
api_router.include_router(users.router)
api_router.include_router(profiles.router)
api_router.include_router(foods.router)
api_router.include_router(meals.router)
api_router.include_router(water.router)
api_router.include_router(summary.router)
api_router.include_router(weight.router)
api_router.include_router(exercise.router)
api_router.include_router(dashboard.router)
