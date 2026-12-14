import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models._mixins import CreatedAtMixin, UUIDPKMixin


class ScoringVersion(UUIDPKMixin, CreatedAtMixin, Base):
    __tablename__ = "scoring_versions"

    version: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    consistency_rules: Mapped[dict] = mapped_column(JSONB, nullable=False)
    diversity_rules: Mapped[dict] = mapped_column(JSONB, nullable=False)
    improvement_rules: Mapped[dict] = mapped_column(JSONB, nullable=False)
    maximum_bonus_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("20.00"))
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    rules: Mapped[list["ScoringRule"]] = relationship(back_populates="scoring_version", cascade="all, delete-orphan")


class ScoringRule(UUIDPKMixin, Base):
    __tablename__ = "scoring_rules"

    scoring_version_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("scoring_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    exercise_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("exercises.id"),
        nullable=False,
    )
    points_per_rep: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)

    scoring_version: Mapped[ScoringVersion] = relationship(back_populates="rules")

    __table_args__ = (
        UniqueConstraint("scoring_version_id", "exercise_id", name="uq_scoring_rules_version_exercise"),
        CheckConstraint("points_per_rep >= 0", name="ck_scoring_rules_points_nonneg"),
    )


class WorkoutScore(UUIDPKMixin, CreatedAtMixin, Base):
    __tablename__ = "workout_scores"

    workout_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workouts.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scoring_version_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("scoring_versions.id"),
        nullable=False,
    )
    verified_reps: Mapped[int] = mapped_column(Integer, nullable=False)
    points_per_rep: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    performance_points: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    workout: Mapped["Workout"] = relationship(back_populates="score")  # type: ignore

    __table_args__ = (
        CheckConstraint("verified_reps >= 0", name="ck_workout_scores_reps_nonneg"),
        CheckConstraint("performance_points >= 0", name="ck_workout_scores_points_nonneg"),
    )
