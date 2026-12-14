from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.achievement import Achievement, UserAchievement
from app.models.activity import DailyActivity, UserStreak
from app.schemas.activity import (
    AchievementResponse,
    DailyActivityEntry,
    StreakResponse,
    UserAchievementResponse,
)


async def get_streak(db: AsyncSession, user_id: UUID) -> StreakResponse:
    result = await db.execute(select(UserStreak).where(UserStreak.user_id == user_id))
    streak = result.scalar_one_or_none()
    if streak is None:
        return StreakResponse(
            current_streak=0,
            longest_streak=0,
            last_qualifying_date=None,
            updated_at=None,
        )
    return StreakResponse(
        current_streak=streak.current_streak,
        longest_streak=streak.longest_streak,
        last_qualifying_date=streak.last_qualifying_date,
        updated_at=streak.updated_at,
    )


async def get_daily_activity(
    db: AsyncSession,
    user_id: UUID,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[DailyActivityEntry]:
    stmt = select(DailyActivity).where(DailyActivity.user_id == user_id)
    if start_date is not None:
        stmt = stmt.where(DailyActivity.activity_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(DailyActivity.activity_date <= end_date)
    stmt = stmt.order_by(DailyActivity.activity_date.asc())
    rows = (await db.execute(stmt)).scalars().all()
    return [
        DailyActivityEntry(
            activity_date=row.activity_date,
            verified_workout_count=row.verified_workout_count,
            total_valid_reps=row.total_valid_reps,
            performance_points=row.performance_points,
            distinct_exercises=row.distinct_exercises,
            is_qualifying_day=row.is_qualifying_day,
        )
        for row in rows
    ]


async def list_user_achievements(
    db: AsyncSession, user_id: UUID
) -> list[UserAchievementResponse]:
    stmt = (
        select(UserAchievement, Achievement)
        .join(Achievement, Achievement.id == UserAchievement.achievement_id)
        .where(UserAchievement.user_id == user_id)
        .order_by(UserAchievement.earned_at.desc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        UserAchievementResponse(
            code=ach.code,
            name=ach.name,
            description=ach.description,
            category=ach.category,
            earned_at=record.earned_at,
        )
        for record, ach in rows
    ]


async def list_all_achievements(db: AsyncSession) -> list[AchievementResponse]:
    stmt = select(Achievement).where(Achievement.is_active.is_(True)).order_by(Achievement.category, Achievement.name)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        AchievementResponse(
            code=ach.code,
            name=ach.name,
            description=ach.description,
            category=ach.category,
        )
        for ach in rows
    ]
