from uuid import UUID

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.response import success_response
from app.schemas.user import UpdateProfileRequest
from app.services import user_service

router = APIRouter()


@router.get("/me")
async def get_me(current_user: CurrentUser, db: DbSession):
    data = await user_service.get_me(db, current_user)
    return success_response(data.model_dump())


@router.patch("/me")
async def update_me(payload: UpdateProfileRequest, current_user: CurrentUser, db: DbSession):
    data = await user_service.update_me(db, current_user, payload)
    return success_response(data.model_dump())


@router.get("/{user_id}")
async def get_user_profile(user_id: UUID, current_user: CurrentUser, db: DbSession):
    data = await user_service.get_user_public_profile(db, user_id)
    return success_response(data.model_dump())
