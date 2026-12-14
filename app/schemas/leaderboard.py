from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class LeaderboardPeriodInfo(BaseModel):
    type: str
    starts_at: datetime
    ends_at: datetime


class LeaderboardEntry(BaseModel):
    rank: int
    user_id: UUID
    username: str
    display_name: str
    total_points: Decimal
    performance_points: Decimal
    bonus_points: Decimal
    qualifying_days: int


class LeaderboardResponse(BaseModel):
    period: LeaderboardPeriodInfo
    entries: list[LeaderboardEntry]


class MyRankingResponse(BaseModel):
    period: LeaderboardPeriodInfo
    rank: int | None
    total_points: Decimal
    performance_points: Decimal
    bonus_points: Decimal
    consistency_bonus: Decimal
    diversity_bonus: Decimal
    improvement_bonus: Decimal
    qualifying_days: int
