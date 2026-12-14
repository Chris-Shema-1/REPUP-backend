import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models._mixins import CreatedAtMixin, UUIDPKMixin


class Workout(UUIDPKMixin, CreatedAtMixin, Base):
    __tablename__ = "workouts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exercise_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("exercises.id"),
        nullable=False,
        index=True,
    )
    client_workout_id: Mapped[str | None] = mapped_column(String(64), index=True)
    reported_reps: Mapped[int] = mapped_column(Integer, nullable=False)
    verified_reps: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    client_timezone: Mapped[str] = mapped_column(String(100), nullable=False, default="UTC")
    model_version: Mapped[str | None] = mapped_column(String(100))
    config_version: Mapped[str | None] = mapped_column(String(100))
    app_version: Mapped[str | None] = mapped_column(String(30))
    device_metadata: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="submitted", index=True)

    verification: Mapped["WorkoutVerification"] = relationship(
        back_populates="workout",
        uselist=False,
        cascade="all, delete-orphan",
    )
    score: Mapped["WorkoutScore"] = relationship(  # type: ignore
        back_populates="workout",
        uselist=False,
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint("reported_reps >= 0", name="ck_workouts_reported_reps_nonneg"),
        CheckConstraint("duration_seconds >= 0", name="ck_workouts_duration_nonneg"),
        CheckConstraint("completed_at >= started_at", name="ck_workouts_completed_after_start"),
        UniqueConstraint("user_id", "client_workout_id", name="uq_workouts_user_client_id"),
        Index("ix_workouts_user_started", "user_id", "started_at"),
    )


class WorkoutVerification(UUIDPKMixin, CreatedAtMixin, Base):
    __tablename__ = "workout_verifications"

    workout_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workouts.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    verified_reps: Mapped[int | None] = mapped_column(Integer)
    confidence_summary: Mapped[dict | None] = mapped_column(JSONB)
    integrity_flags: Mapped[dict | None] = mapped_column(JSONB)
    verification_reason: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    workout: Mapped[Workout] = relationship(back_populates="verification")
