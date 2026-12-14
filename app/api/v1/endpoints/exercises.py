from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbSession
from app.core.response import success_response
from app.models.exercise import Exercise
from app.schemas.exercise import ExerciseResponse

router = APIRouter()


@router.get("")
async def list_exercises(db: DbSession):
    rows = (
        await db.execute(select(Exercise).where(Exercise.is_active.is_(True)).order_by(Exercise.name))
    ).scalars().all()
    data = [ExerciseResponse.model_validate(e).model_dump() for e in rows]
    return success_response(data)
