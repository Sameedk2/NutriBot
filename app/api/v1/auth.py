from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import (
    AuthServiceDep,
    CurrentUser,
    get_optional_access_claims,
)
from app.api.openapi import errors
from app.core.rate_limit import ip_rate_limit
from app.core.security import AccessClaims
from app.schemas.auth import (
    AuthResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenPair,
    VerifyEmailRequest,
)
from app.schemas.user import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account with email and password",
    description="Creates the account, sends an email-verification link and signs the user in.",
    responses=errors(409, 429),
    dependencies=[Depends(ip_rate_limit("register", limit=10, window_seconds=3600))],
)
async def register(body: RegisterRequest, service: AuthServiceDep) -> AuthResponse:
    user, tokens = await service.register(
        email=body.email, password=body.password.get_secret_value(), full_name=body.full_name
    )
    return AuthResponse(user=UserRead.model_validate(user), tokens=tokens)


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Sign in with email and password",
    responses=errors(401, 403, 429),
    dependencies=[Depends(ip_rate_limit("login", limit=10, window_seconds=60))],
)
async def login(body: LoginRequest, service: AuthServiceDep) -> AuthResponse:
    user, tokens = await service.login(email=body.email, password=body.password.get_secret_value())
    return AuthResponse(user=UserRead.model_validate(user), tokens=tokens)


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary="Exchange a refresh token for a new token pair",
    description=(
        "Refresh tokens are single-use. The old one is invalidated; presenting it again "
        "revokes the whole session as a theft precaution."
    ),
    responses=errors(401, 429),
    dependencies=[Depends(ip_rate_limit("refresh", limit=30, window_seconds=60))],
)
async def refresh(body: RefreshRequest, service: AuthServiceDep) -> TokenPair:
    return await service.refresh(body.refresh_token)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="End this session",
    description=(
        "Revokes the session identified by the refresh token. If an access token is also "
        "sent, it stops working immediately too. Always 204, even for unknown tokens."
    ),
)
async def logout(
    body: LogoutRequest,
    service: AuthServiceDep,
    claims: Annotated[AccessClaims | None, Depends(get_optional_access_claims)],
) -> Response:
    await service.logout(body.refresh_token, claims)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/logout-all",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="End every session on every device",
    responses=errors(401),
)
async def logout_all(user: CurrentUser, service: AuthServiceDep) -> Response:
    await service.logout_everywhere(user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/change-password",
    response_model=TokenPair,
    summary="Change password",
    description="Signs out all other sessions and returns a fresh token pair for this one.",
    responses=errors(400, 401, 429),
    dependencies=[Depends(ip_rate_limit("change_password", limit=10, window_seconds=3600))],
)
async def change_password(
    body: ChangePasswordRequest, user: CurrentUser, service: AuthServiceDep
) -> TokenPair:
    return await service.change_password(
        user,
        current_password=body.current_password.get_secret_value(),
        new_password=body.new_password.get_secret_value(),
    )


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    summary="Request a password-reset email",
    description="Always responds the same way, so it can't be used to discover registered emails.",
    responses=errors(429),
    dependencies=[Depends(ip_rate_limit("forgot_password", limit=5, window_seconds=3600))],
)
async def forgot_password(body: ForgotPasswordRequest, service: AuthServiceDep) -> MessageResponse:
    await service.request_password_reset(body.email)
    return MessageResponse(message="If that email is registered, a reset link has been sent.")


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Set a new password using an emailed token",
    description="Signs out all existing sessions. The user must log in again afterwards.",
    responses=errors(400, 429),
    dependencies=[Depends(ip_rate_limit("reset_password", limit=10, window_seconds=3600))],
)
async def reset_password(body: ResetPasswordRequest, service: AuthServiceDep) -> MessageResponse:
    await service.reset_password(
        raw_token=body.token, new_password=body.new_password.get_secret_value()
    )
    return MessageResponse(message="Password updated. Please sign in with your new password.")


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    summary="Confirm an email address using an emailed token",
    responses=errors(400, 429),
    dependencies=[Depends(ip_rate_limit("verify_email", limit=20, window_seconds=3600))],
)
async def verify_email(body: VerifyEmailRequest, service: AuthServiceDep) -> MessageResponse:
    await service.verify_email(body.token)
    return MessageResponse(message="Email verified.")


@router.post(
    "/resend-verification",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Send the verification email again",
    responses=errors(401, 429),
)
async def resend_verification(user: CurrentUser, service: AuthServiceDep) -> Response:
    await service.resend_verification(user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
