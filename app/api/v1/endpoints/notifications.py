from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.deps import CurrentUser, DbSession
from app.core.response import PaginationParams, success_response
from app.schemas.notification import NotificationPreferenceUpdate
from app.services import notification_service

router = APIRouter()


@router.get("")
async def list_notifications(
    current_user: CurrentUser,
    db: DbSession,
    pagination: PaginationParams = Depends(),
):
    items, meta = await notification_service.list_notifications(db, current_user.id, pagination)
    return success_response([item.model_dump() for item in items], meta=meta)


@router.patch("/{notification_id}/read")
async def mark_notification_read(
    notification_id: UUID, current_user: CurrentUser, db: DbSession
):
    data = await notification_service.mark_notification_read(
        db, current_user.id, notification_id
    )
    return success_response(data.model_dump())


@router.get("/preferences")
async def get_preferences(current_user: CurrentUser, db: DbSession):
    data = await notification_service.get_preferences(db, current_user.id)
    return success_response(data.model_dump())


@router.patch("/preferences")
async def update_preferences(
    payload: NotificationPreferenceUpdate, current_user: CurrentUser, db: DbSession
):
    data = await notification_service.update_preferences(db, current_user.id, payload)
    return success_response(data.model_dump())
