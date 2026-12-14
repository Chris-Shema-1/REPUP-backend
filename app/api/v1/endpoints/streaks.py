from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.response import success_response
from app.services import activity_service

router = APIRouter()


@router.get("/me")
async def get_my_streak(current_user: CurrentUser, db: DbSession):
    data = await activity_service.get_streak(db, current_user.id)
    return success_response(data.model_dump())
