from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.core.response import success_response
from app.schemas.league import (
    InvitationCreateRequest,
    JoinLeagueRequest,
    LeagueCreateRequest,
)
from app.services import league_service

router = APIRouter()


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_league(
    payload: LeagueCreateRequest, current_user: CurrentUser, db: DbSession
):
    data = await league_service.create_league(db, current_user.id, payload)
    return success_response(data.model_dump())


@router.get("")
async def list_my_leagues(current_user: CurrentUser, db: DbSession):
    data = await league_service.list_my_leagues(db, current_user.id)
    return success_response([item.model_dump() for item in data])


@router.get("/{league_id}")
async def get_league(league_id: UUID, current_user: CurrentUser, db: DbSession):
    data = await league_service.get_league(db, current_user.id, league_id)
    return success_response(data.model_dump())


@router.get("/{league_id}/members")
async def list_members(league_id: UUID, current_user: CurrentUser, db: DbSession):
    data = await league_service.list_members(db, current_user.id, league_id)
    return success_response([item.model_dump() for item in data])


@router.post("/{league_id}/invitations", status_code=status.HTTP_201_CREATED)
async def create_invitation(
    league_id: UUID,
    payload: InvitationCreateRequest,
    current_user: CurrentUser,
    db: DbSession,
):
    data = await league_service.create_invitation(db, current_user.id, league_id, payload)
    return success_response(data.model_dump())


@router.post("/join")
async def join_league(
    payload: JoinLeagueRequest, current_user: CurrentUser, db: DbSession
):
    data = await league_service.join_league(db, current_user.id, payload)
    return success_response(data.model_dump())


@router.post("/{league_id}/leave")
async def leave_league(league_id: UUID, current_user: CurrentUser, db: DbSession):
    await league_service.leave_league(db, current_user.id, league_id)
    return success_response({"left": True})
