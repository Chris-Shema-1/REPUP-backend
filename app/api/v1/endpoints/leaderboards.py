from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.deps import CurrentUser, DbSession
from app.core.response import PaginationParams, success_response
from app.services import leaderboard_service

router = APIRouter()


@router.get("/global")
async def get_global(
    current_user: CurrentUser,
    db: DbSession,
    pagination: PaginationParams = Depends(),
):
    data, meta = await leaderboard_service.get_global_leaderboard(db, pagination)
    payload = data.model_dump()
    return success_response(payload, meta=meta)


@router.get("/global/me")
async def get_global_me(current_user: CurrentUser, db: DbSession):
    data = await leaderboard_service.get_my_global_ranking(db, current_user.id)
    return success_response(data.model_dump())


@router.get("/leagues/{league_id}")
async def get_league_leaderboard(
    league_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    pagination: PaginationParams = Depends(),
):
    data, meta = await leaderboard_service.get_league_leaderboard(
        db, current_user.id, league_id, pagination
    )
    return success_response(data.model_dump(), meta=meta)


@router.get("/leagues/{league_id}/me")
async def get_league_me(league_id: UUID, current_user: CurrentUser, db: DbSession):
    data = await leaderboard_service.get_my_league_ranking(db, current_user.id, league_id)
    return success_response(data.model_dump())
