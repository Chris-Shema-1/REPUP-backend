from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class StreakResponse(BaseModel):
    current_streak: int
    longest_streak: int
    last_qualifying_date: date | None
    updated_at: datetime | None = None


class DailyActivityEntry(BaseModel):
    activity_date: date
    verified_workout_count: int
    total_valid_reps: int
    performance_points: Decimal
    distinct_exercises: int
    is_qualifying_day: bool


class AchievementResponse(BaseModel):
    code: str
    name: str
    description: str
    category: str


class UserAchievementResponse(BaseModel):
    code: str
    name: str
    description: str
    category: str
    earned_at: datetime
