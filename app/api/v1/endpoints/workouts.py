from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, DbSession, get_idempotency_key
from app.core.response import PaginationParams, success_response
from app.schemas.workout import WorkoutSubmitRequest
from app.services import workout_service

router = APIRouter()


@router.post("", status_code=status.HTTP_201_CREATED)
async def submit_workout(
    payload: WorkoutSubmitRequest,
    current_user: CurrentUser,
    db: DbSession,
    idempotency_key: str | None = Depends(get_idempotency_key),
):
    data = await workout_service.submit_workout(db, current_user.id, payload, idempotency_key)
    return success_response(data.model_dump())


@router.get("")
async def list_workouts(
    current_user: CurrentUser,
    db: DbSession,
    pagination: PaginationParams = Depends(),
):
    items, meta = await workout_service.list_workouts(db, current_user.id, pagination)
    return success_response([item.model_dump() for item in items], meta=meta)


@router.get("/{workout_id}")
async def get_workout(workout_id: UUID, current_user: CurrentUser, db: DbSession):
    data = await workout_service.get_workout(db, current_user.id, workout_id)
    return success_response(data.model_dump())


@router.get("/{workout_id}/score")
async def get_workout_score(workout_id: UUID, current_user: CurrentUser, db: DbSession):
    data = await workout_service.get_workout_score(db, current_user.id, workout_id)
    return success_response(data.model_dump())
