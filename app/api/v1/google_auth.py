from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Query, Response
from fastapi.responses import RedirectResponse

from app.api.dependencies import GoogleAuthServiceDep, SettingsDep
from app.api.openapi import errors
from app.core.rate_limit import ip_rate_limit
from app.schemas.auth import AuthResponse, GoogleSignInRequest
from app.schemas.user import UserRead
from app.services.google_oauth import GoogleAccessDeniedError, InvalidOAuthStateError

router = APIRouter(prefix="/auth/google", tags=["auth"])

_STATE_COOKIE = "nutribot_oauth_state"
_COOKIE_PATH = "/api/v1/auth/google"
_COOKIE_MAX_AGE = 600
_rate_limit = Depends(ip_rate_limit("google", limit=20, window_seconds=60))


@router.post(
    "",
    response_model=AuthResponse,
    summary="Continue with Google (ID token)",
    description=(
        "For web/mobile clients using Google Identity Services. The ID token is verified "
        "server-side (signature, issuer, audience, expiry, verified email); profile data sent by "
        "the client is never trusted. Finds the linked account, links by verified email, or "
        "creates a new account, then issues NutriBot tokens."
    ),
    responses=errors(401, 403, 409, 429, 503),
    dependencies=[_rate_limit],
)
async def google_sign_in(body: GoogleSignInRequest, service: GoogleAuthServiceDep) -> AuthResponse:
    result = await service.sign_in_with_id_token(body.id_token, nonce=body.nonce)
    return AuthResponse(user=UserRead.model_validate(result.user), tokens=result.tokens)


@router.get(
    "/login",
    status_code=302,
    response_class=RedirectResponse,
    summary="Start the Google redirect flow",
    description=(
        "Redirects the browser to Google (authorization code + PKCE + state + nonce) and sets a "
        "short-lived HttpOnly cookie that binds the flow to this browser."
    ),
    responses=errors(429, 503),
    dependencies=[_rate_limit],
)
async def google_login(service: GoogleAuthServiceDep, settings: SettingsDep) -> RedirectResponse:
    url, state = await service.begin_redirect_flow()
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        _STATE_COOKIE,
        state,
        max_age=_COOKIE_MAX_AGE,
        path=_COOKIE_PATH,
        httponly=True,
        secure=not settings.is_local,
        samesite="lax",  # must be sent on the top-level redirect back from Google
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get(
    "/callback",
    response_model=AuthResponse,
    summary="Finish the Google redirect flow",
    description=(
        "Google redirects here with `code` and `state`. The state must match the cookie set by "
        "`/login` and is single-use. Returns NutriBot tokens as JSON."
    ),
    responses=errors(400, 401, 403, 409, 429, 503),
    dependencies=[_rate_limit],
)
async def google_callback(
    response: Response,
    service: GoogleAuthServiceDep,
    state: Annotated[str | None, Query(max_length=256)] = None,
    code: Annotated[str | None, Query(max_length=2048)] = None,
    error: Annotated[str | None, Query(max_length=128)] = None,
    state_cookie: Annotated[str | None, Cookie(alias=_STATE_COOKIE)] = None,
) -> AuthResponse:
    if error is not None:
        raise GoogleAccessDeniedError()
    if not state or not code:
        raise InvalidOAuthStateError()

    result = await service.complete_redirect_flow(code=code, state=state, cookie_state=state_cookie)
    # The state is already single-use server-side; also drop the browser's copy.
    response.delete_cookie(_STATE_COOKIE, path=_COOKIE_PATH)
    response.headers["Cache-Control"] = "no-store"
    return AuthResponse(user=UserRead.model_validate(result.user), tokens=result.tokens)
