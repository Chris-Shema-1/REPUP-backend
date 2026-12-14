from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class LeagueCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    description: str | None = None
    member_limit: int = Field(default=50, ge=2, le=500)


class LeagueResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    owner_id: UUID
    member_limit: int
    status: str
    created_at: datetime
    member_count: int | None = None


class LeagueMemberResponse(BaseModel):
    user_id: UUID
    username: str
    display_name: str
    role: str
    membership_status: str
    joined_at: datetime


class InvitationCreateRequest(BaseModel):
    expires_in_hours: int = Field(default=72, ge=1, le=720)


class InvitationResponse(BaseModel):
    invitation_code: str
    expires_at: datetime


class JoinLeagueRequest(BaseModel):
    invitation_code: str = Field(min_length=1, max_length=128)
