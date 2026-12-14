from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.response import success_response
from app.services import activity_service

router = APIRouter()


@router.get("")
async def list_achievements(current_user: CurrentUser, db: DbSession):
    data = await activity_service.list_all_achievements(db)
    return success_response([item.model_dump() for item in data])


@router.get("/me")
async def list_my_achievements(current_user: CurrentUser, db: DbSession):
    data = await activity_service.list_user_achievements(db, current_user.id)
    return success_response([item.model_dump() for item in data])
