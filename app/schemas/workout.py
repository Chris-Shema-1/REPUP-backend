from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class WorkoutSubmitRequest(BaseModel):
    client_workout_id: str | None = Field(default=None, max_length=64)
    exercise_code: str = Field(min_length=1, max_length=30)
    reported_reps: int = Field(ge=0, le=10000)
    started_at: datetime
    completed_at: datetime
    duration_seconds: int = Field(ge=0, le=24 * 3600)
    client_timezone: str = Field(default="UTC", max_length=100)
    model_version: str | None = Field(default=None, max_length=100)
    config_version: str | None = Field(default=None, max_length=100)
    app_version: str | None = Field(default=None, max_length=30)
    integrity_metadata: dict[str, Any] | None = None

    @field_validator("exercise_code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("completed_at")
    @classmethod
    def completed_after_started(cls, v: datetime, info):
        started = info.data.get("started_at")
        if started and v < started:
            raise ValueError("completed_at must be on or after started_at")
        return v


class WorkoutResponse(BaseModel):
    id: UUID
    exercise_code: str
    status: str
    reported_reps: int
    verified_reps: int | None
    started_at: datetime
    completed_at: datetime
    duration_seconds: int
    performance_points: Decimal | None = None
    scoring_version: str | None = None
    created_at: datetime


class WorkoutSummaryResponse(BaseModel):
    id: UUID
    exercise_code: str
    status: str
    verified_reps: int | None
    reported_reps: int
    performance_points: Decimal | None
    completed_at: datetime


class WorkoutScoreResponse(BaseModel):
    workout_id: UUID
    exercise_code: str
    verified_reps: int
    points_per_rep: Decimal
    performance_points: Decimal
    scoring_version: str
