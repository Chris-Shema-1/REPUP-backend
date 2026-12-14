from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class UserMeResponse(BaseModel):
    id: UUID
    email: EmailStr
    username: str
    display_name: str
    country_code: str | None = None
    timezone: str
    preferred_language: str
    profile_picture_url: str | None = None
    profile_visibility: str
    account_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class UserPublicProfile(BaseModel):
    id: UUID
    username: str
    display_name: str
    profile_picture_url: str | None = None
    country_code: str | None = None

    model_config = {"from_attributes": True}


class UpdateProfileRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    timezone: str | None = Field(default=None, max_length=100)
    preferred_language: str | None = Field(default=None, max_length=10)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    profile_picture_url: str | None = None
    profile_visibility: str | None = Field(default=None, pattern="^(public|private|friends)$")
