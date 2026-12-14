from datetime import datetime, time
from uuid import UUID

from pydantic import BaseModel


class NotificationResponse(BaseModel):
    id: UUID
    notification_type: str
    title: str
    message: str
    reference_type: str | None
    reference_id: UUID | None
    read_at: datetime | None
    created_at: datetime


class NotificationPreferenceResponse(BaseModel):
    competition_updates: bool
    streak_reminders: bool
    achievement_updates: bool
    social_updates: bool
    quiet_hours_start: time | None
    quiet_hours_end: time | None


class NotificationPreferenceUpdate(BaseModel):
    competition_updates: bool | None = None
    streak_reminders: bool | None = None
    achievement_updates: bool | None = None
    social_updates: bool | None = None
    quiet_hours_start: time | None = None
    quiet_hours_end: time | None = None
