from datetime import date

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.core.response import success_response
from app.services import activity_service

router = APIRouter()


@router.get("/me")
async def get_my_activity(
    current_user: CurrentUser,
    db: DbSession,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    data = await activity_service.get_daily_activity(db, current_user.id, start_date, end_date)
    return success_response([entry.model_dump() for entry in data])
