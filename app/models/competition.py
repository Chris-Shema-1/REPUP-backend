import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models._mixins import CreatedAtMixin, UUIDPKMixin


class LeaderboardPeriod(UUIDPKMixin, CreatedAtMixin, Base):
    __tablename__ = "leaderboard_periods"

    period_type: Mapped[str] = mapped_column(String(20), nullable=False, default="weekly")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    __table_args__ = (
        UniqueConstraint("period_type", "starts_at", name="uq_leaderboard_periods_type_start"),
        Index("ix_leaderboard_periods_starts", "starts_at"),
    )


class CompetitionScore(UUIDPKMixin, Base):
    __tablename__ = "competition_scores"

    period_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("leaderboard_periods.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    league_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("leagues.id", ondelete="CASCADE"),
        index=True,
    )
    performance_points: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    consistency_bonus: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    diversity_bonus: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    improvement_bonus: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    total_points: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    qualifying_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    first_scored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    __table_args__ = (
        # Composite indexes for ranking queries
        Index(
            "ix_competition_scores_rank",
            "period_id",
            "league_id",
            "total_points",
        ),
        Index("ix_competition_scores_user_period", "user_id", "period_id"),
        # Unique per period+user+league (NULL league_id is global). Use a partial unique index for global.
        UniqueConstraint("period_id", "user_id", "league_id", name="uq_competition_scores_period_user_league"),
    )
