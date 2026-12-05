"""Shared FastAPI dependencies. Resources are owned by ``app.state`` (created in the lifespan)."""

from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.rate_limit import RateLimiter
from app.core.security import AccessClaims, PasswordService
from app.models import User
from app.repositories.auth_repository import AuthRepository
from app.repositories.exercise_repository import ExerciseRepository
from app.repositories.food_repository import FoodRepository
from app.repositories.meal_repository import MealRepository
from app.repositories.profile_repository import ProfileRepository
from app.repositories.user_repository import UserRepository
from app.repositories.water_repository import WaterRepository
from app.repositories.weight_repository import WeightRepository
from app.services.auth_service import AuthService
from app.services.clock_service import UserClock
from app.services.dashboard_service import DashboardService
from app.services.email_service import EmailDispatcher, EmailService
from app.services.exercise_service import ExerciseService
from app.services.food_service import FoodService
from app.services.google_auth_service import GoogleAuthService
from app.services.google_oauth import GoogleOAuthClient, GoogleTokenVerifier
from app.services.meal_service import MealService
from app.services.profile_service import ProfileService
from app.services.summary_service import SummaryService
from app.services.token_service import TokenService
from app.services.water_service import WaterService
from app.services.weight_service import WeightService


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One session per request. Services commit explicitly; any error rolls back.

    There is deliberately no auto-commit on exit: depending on the FastAPI version, exit code
    can run after the response is sent, which would let a client race its own commit.
    """
    factory = cast("async_sessionmaker[AsyncSession]", request.app.state.session_factory)
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_redis(request: Request) -> Redis:
    return cast(Redis, request.app.state.redis)


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DbSession = Annotated[AsyncSession, Depends(get_db_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


# ---------------------------------------------------------------------------- auth wiring


def get_password_service(request: Request) -> PasswordService:
    return cast(PasswordService, request.app.state.password_service)


def get_rate_limiter(request: Request) -> RateLimiter:
    return cast(RateLimiter, request.app.state.rate_limiter)


def get_email_dispatcher(request: Request) -> EmailDispatcher:
    return cast(EmailDispatcher, request.app.state.email_dispatcher)


def get_user_repository(session: DbSession) -> UserRepository:
    return UserRepository(session)


def get_auth_repository(session: DbSession) -> AuthRepository:
    return AuthRepository(session)


def get_token_service(
    settings: SettingsDep,
    redis: RedisDep,
    auth_repo: Annotated[AuthRepository, Depends(get_auth_repository)],
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
) -> TokenService:
    return TokenService(settings, auth_repo, user_repo, redis)


def get_auth_service(
    settings: SettingsDep,
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    auth_repo: Annotated[AuthRepository, Depends(get_auth_repository)],
    tokens: Annotated[TokenService, Depends(get_token_service)],
    passwords: Annotated[PasswordService, Depends(get_password_service)],
    dispatcher: Annotated[EmailDispatcher, Depends(get_email_dispatcher)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> AuthService:
    return AuthService(
        settings=settings,
        user_repo=user_repo,
        auth_repo=auth_repo,
        tokens=tokens,
        passwords=passwords,
        emails=EmailService(settings, dispatcher),
        rate_limiter=rate_limiter,
    )


def get_google_auth_service(
    request: Request,
    settings: SettingsDep,
    redis: RedisDep,
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    auth_repo: Annotated[AuthRepository, Depends(get_auth_repository)],
    tokens: Annotated[TokenService, Depends(get_token_service)],
) -> GoogleAuthService:
    return GoogleAuthService(
        user_repo=user_repo,
        auth_repo=auth_repo,
        tokens=tokens,
        verifier=cast(GoogleTokenVerifier, request.app.state.google_verifier),
        oauth_client=GoogleOAuthClient(settings, request.app.state.http_client, redis),
    )


_bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login")


async def get_optional_access_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    tokens: Annotated[TokenService, Depends(get_token_service)],
) -> AccessClaims | None:
    if credentials is None:
        return None
    return await tokens.authenticate_access_token(credentials.credentials)


async def get_access_claims(
    claims: Annotated[AccessClaims | None, Depends(get_optional_access_claims)],
) -> AccessClaims:
    if claims is None:
        raise UnauthorizedError(
            "Authentication required",
            code="NOT_AUTHENTICATED",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return claims


async def get_current_user(
    claims: Annotated[AccessClaims, Depends(get_access_claims)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> User:
    user = await users.get_by_id(claims.user_id)
    if user is None:
        raise UnauthorizedError(
            "Invalid access token", code="INVALID_TOKEN", headers={"WWW-Authenticate": "Bearer"}
        )
    if not user.is_active:
        raise ForbiddenError("This account has been disabled", code="ACCOUNT_DISABLED")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
GoogleAuthServiceDep = Annotated[GoogleAuthService, Depends(get_google_auth_service)]


def get_profile_repository(session: DbSession) -> ProfileRepository:
    return ProfileRepository(session)


def get_profile_service(
    repo: Annotated[ProfileRepository, Depends(get_profile_repository)],
) -> ProfileService:
    return ProfileService(repo)


ProfileServiceDep = Annotated[ProfileService, Depends(get_profile_service)]


def get_food_repository(session: DbSession) -> FoodRepository:
    return FoodRepository(session)


def get_food_service(repo: Annotated[FoodRepository, Depends(get_food_repository)]) -> FoodService:
    return FoodService(repo)


FoodServiceDep = Annotated[FoodService, Depends(get_food_service)]


def get_meal_repository(session: DbSession) -> MealRepository:
    return MealRepository(session)


def get_water_repository(session: DbSession) -> WaterRepository:
    return WaterRepository(session)


def get_user_clock(
    profiles: Annotated[ProfileRepository, Depends(get_profile_repository)],
) -> UserClock:
    return UserClock(profiles)


ClockDep = Annotated[UserClock, Depends(get_user_clock)]


def get_meal_service(
    meals: Annotated[MealRepository, Depends(get_meal_repository)],
    foods: Annotated[FoodRepository, Depends(get_food_repository)],
    clock: ClockDep,
) -> MealService:
    return MealService(meals, foods, clock)


def get_water_service(
    water: Annotated[WaterRepository, Depends(get_water_repository)],
    profiles: Annotated[ProfileRepository, Depends(get_profile_repository)],
    clock: ClockDep,
) -> WaterService:
    return WaterService(water, profiles, clock)


def get_summary_service(
    meals: Annotated[MealRepository, Depends(get_meal_repository)],
    water: Annotated[WaterRepository, Depends(get_water_repository)],
    profiles: Annotated[ProfileRepository, Depends(get_profile_repository)],
    clock: ClockDep,
) -> SummaryService:
    return SummaryService(meals, water, profiles, clock)


MealServiceDep = Annotated[MealService, Depends(get_meal_service)]
WaterServiceDep = Annotated[WaterService, Depends(get_water_service)]
SummaryServiceDep = Annotated[SummaryService, Depends(get_summary_service)]


def get_weight_repository(session: DbSession) -> WeightRepository:
    return WeightRepository(session)


def get_exercise_repository(session: DbSession) -> ExerciseRepository:
    return ExerciseRepository(session)


def get_weight_service(
    weights: Annotated[WeightRepository, Depends(get_weight_repository)],
    profiles: Annotated[ProfileRepository, Depends(get_profile_repository)],
    clock: ClockDep,
) -> WeightService:
    return WeightService(weights, profiles, clock)


def get_exercise_service(
    exercises: Annotated[ExerciseRepository, Depends(get_exercise_repository)],
    weights: Annotated[WeightRepository, Depends(get_weight_repository)],
    profiles: Annotated[ProfileRepository, Depends(get_profile_repository)],
    clock: ClockDep,
) -> ExerciseService:
    return ExerciseService(exercises, weights, profiles, clock)


WeightServiceDep = Annotated[WeightService, Depends(get_weight_service)]
ExerciseServiceDep = Annotated[ExerciseService, Depends(get_exercise_service)]


def get_dashboard_service(
    summary: Annotated[SummaryService, Depends(get_summary_service)],
    weight: Annotated[WeightService, Depends(get_weight_service)],
    meals: Annotated[MealRepository, Depends(get_meal_repository)],
    water: Annotated[WaterRepository, Depends(get_water_repository)],
    exercises: Annotated[ExerciseRepository, Depends(get_exercise_repository)],
    clock: ClockDep,
) -> DashboardService:
    return DashboardService(summary, weight, meals, water, exercises, clock)


DashboardServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]
