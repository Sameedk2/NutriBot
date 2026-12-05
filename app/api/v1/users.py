from fastapi import APIRouter

from app.api.dependencies import AuthServiceDep, CurrentUser
from app.api.openapi import errors
from app.schemas.user import UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserRead, summary="Get the current user", responses=errors(401))
async def get_me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.patch(
    "/me", response_model=UserRead, summary="Update the current user", responses=errors(401)
)
async def update_me(body: UserUpdate, user: CurrentUser, service: AuthServiceDep) -> UserRead:
    updated = await service.update_full_name(user, body.full_name)
    return UserRead.model_validate(updated)
