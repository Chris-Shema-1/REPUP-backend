from decimal import Decimal
from uuid import UUID

from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.response import PaginationMeta, PaginationParams
from app.models.competition import CompetitionScore, LeaderboardPeriod
from app.models.league import LeagueMember
from app.models.profile import UserProfile
from app.models.user import User
from app.schemas.leaderboard import (
    LeaderboardEntry,
    LeaderboardPeriodInfo,
    LeaderboardResponse,
    MyRankingResponse,
)
from app.services.scoring_service import get_or_create_current_period


async def get_global_leaderboard(
    db: AsyncSession, pagination: PaginationParams
) -> tuple[LeaderboardResponse, PaginationMeta]:
    period = await get_or_create_current_period(db)

    total_stmt = (
        select(func.count())
        .select_from(CompetitionScore)
        .where(CompetitionScore.period_id == period.id, CompetitionScore.league_id.is_(None))
    )
    total = int((await db.execute(total_stmt)).scalar() or 0)

    stmt = (
        select(CompetitionScore, User.username, UserProfile.display_name)
        .join(User, User.id == CompetitionScore.user_id)
        .join(UserProfile, UserProfile.user_id == User.id)
        .where(
            CompetitionScore.period_id == period.id,
            CompetitionScore.league_id.is_(None),
        )
        .order_by(
            desc(CompetitionScore.total_points),
            desc(CompetitionScore.performance_points),
            desc(CompetitionScore.qualifying_days),
            asc(CompetitionScore.first_scored_at),
        )
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )

    rows = (await db.execute(stmt)).all()
    entries: list[LeaderboardEntry] = []
    for i, (score, username, display_name) in enumerate(rows):
        entries.append(
            LeaderboardEntry(
                rank=pagination.offset + i + 1,
                user_id=score.user_id,
                username=username,
                display_name=display_name,
                total_points=score.total_points,
                performance_points=score.performance_points,
                bonus_points=Decimal(score.consistency_bonus + score.diversity_bonus + score.improvement_bonus),
                qualifying_days=score.qualifying_days,
            )
        )

    response = LeaderboardResponse(
        period=_period_info(period),
        entries=entries,
    )
    return response, pagination.meta(total)


async def get_my_global_ranking(db: AsyncSession, user_id: UUID) -> MyRankingResponse:
    period = await get_or_create_current_period(db)
    return await _get_ranking(db, user_id, period, league_id=None)


async def get_league_leaderboard(
    db: AsyncSession,
    user_id: UUID,
    league_id: UUID,
    pagination: PaginationParams,
) -> tuple[LeaderboardResponse, PaginationMeta]:
    await _require_league_member(db, user_id, league_id)
    period = await get_or_create_current_period(db)

    total_stmt = (
        select(func.count())
        .select_from(CompetitionScore)
        .where(
            CompetitionScore.period_id == period.id,
            CompetitionScore.league_id == league_id,
        )
    )
    total = int((await db.execute(total_stmt)).scalar() or 0)

    stmt = (
        select(CompetitionScore, User.username, UserProfile.display_name)
        .join(User, User.id == CompetitionScore.user_id)
        .join(UserProfile, UserProfile.user_id == User.id)
        .where(
            CompetitionScore.period_id == period.id,
            CompetitionScore.league_id == league_id,
        )
        .order_by(
            desc(CompetitionScore.total_points),
            desc(CompetitionScore.performance_points),
            desc(CompetitionScore.qualifying_days),
            asc(CompetitionScore.first_scored_at),
        )
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )

    rows = (await db.execute(stmt)).all()
    entries: list[LeaderboardEntry] = []
    for i, (score, username, display_name) in enumerate(rows):
        entries.append(
            LeaderboardEntry(
                rank=pagination.offset + i + 1,
                user_id=score.user_id,
                username=username,
                display_name=display_name,
                total_points=score.total_points,
                performance_points=score.performance_points,
                bonus_points=Decimal(score.consistency_bonus + score.diversity_bonus + score.improvement_bonus),
                qualifying_days=score.qualifying_days,
            )
        )

    response = LeaderboardResponse(
        period=_period_info(period),
        entries=entries,
    )
    return response, pagination.meta(total)


async def get_my_league_ranking(
    db: AsyncSession, user_id: UUID, league_id: UUID
) -> MyRankingResponse:
    await _require_league_member(db, user_id, league_id)
    period = await get_or_create_current_period(db)
    return await _get_ranking(db, user_id, period, league_id=league_id)


async def _get_ranking(
    db: AsyncSession, user_id: UUID, period: LeaderboardPeriod, league_id: UUID | None
) -> MyRankingResponse:
    query = select(CompetitionScore).where(
        CompetitionScore.period_id == period.id,
        CompetitionScore.user_id == user_id,
    )
    if league_id is None:
        query = query.where(CompetitionScore.league_id.is_(None))
    else:
        query = query.where(CompetitionScore.league_id == league_id)

    score = (await db.execute(query)).scalar_one_or_none()

    if score is None:
        return MyRankingResponse(
            period=_period_info(period),
            rank=None,
            total_points=Decimal("0"),
            performance_points=Decimal("0"),
            bonus_points=Decimal("0"),
            consistency_bonus=Decimal("0"),
            diversity_bonus=Decimal("0"),
            improvement_bonus=Decimal("0"),
            qualifying_days=0,
        )

    ahead_stmt = (
        select(func.count())
        .select_from(CompetitionScore)
        .where(
            CompetitionScore.period_id == period.id,
            CompetitionScore.league_id.is_(None) if league_id is None else CompetitionScore.league_id == league_id,
        )
    )
    # Count rows ranked strictly ahead based on tie-break order
    ahead_stmt = ahead_stmt.where(
        (CompetitionScore.total_points > score.total_points)
        | (
            (CompetitionScore.total_points == score.total_points)
            & (CompetitionScore.performance_points > score.performance_points)
        )
        | (
            (CompetitionScore.total_points == score.total_points)
            & (CompetitionScore.performance_points == score.performance_points)
            & (CompetitionScore.qualifying_days > score.qualifying_days)
        )
        | (
            (CompetitionScore.total_points == score.total_points)
            & (CompetitionScore.performance_points == score.performance_points)
            & (CompetitionScore.qualifying_days == score.qualifying_days)
            & (CompetitionScore.first_scored_at < score.first_scored_at)
        )
    )
    ahead = int((await db.execute(ahead_stmt)).scalar() or 0)

    return MyRankingResponse(
        period=_period_info(period),
        rank=ahead + 1,
        total_points=score.total_points,
        performance_points=score.performance_points,
        bonus_points=Decimal(score.consistency_bonus + score.diversity_bonus + score.improvement_bonus),
        consistency_bonus=score.consistency_bonus,
        diversity_bonus=score.diversity_bonus,
        improvement_bonus=score.improvement_bonus,
        qualifying_days=score.qualifying_days,
    )


def _period_info(period: LeaderboardPeriod) -> LeaderboardPeriodInfo:
    return LeaderboardPeriodInfo(
        type=period.period_type,
        starts_at=period.starts_at,
        ends_at=period.ends_at,
    )


async def _require_league_member(db: AsyncSession, user_id: UUID, league_id: UUID) -> LeagueMember:
    stmt = select(LeagueMember).where(
        LeagueMember.league_id == league_id,
        LeagueMember.user_id == user_id,
        LeagueMember.membership_status == "active",
    )
    member = (await db.execute(stmt)).scalar_one_or_none()
    if member is None:
        raise ForbiddenError("You are not a member of this league.")
    return member
