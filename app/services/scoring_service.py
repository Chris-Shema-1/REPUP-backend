"""Server-authoritative scoring engine.

Responsibilities:
  - Validate submitted workouts against plausibility rules
  - Determine verified repetition count
  - Resolve the active scoring configuration
  - Compute performance points for each workout
  - Aggregate performance points, bonuses, and qualifying days into
    weekly competition scores (global + each private league the user is in)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ValidationError, WorkoutValidationFailed
from app.core.time import local_date_for, week_bounds_utc
from app.models.activity import DailyActivity, UserStreak
from app.models.competition import CompetitionScore, LeaderboardPeriod
from app.models.exercise import Exercise
from app.models.league import LeagueMember
from app.models.scoring import ScoringRule, ScoringVersion, WorkoutScore
from app.models.workout import Workout, WorkoutVerification


# Maximum plausible repetitions per minute, per exercise.
MAX_REPS_PER_MINUTE = {
    "PUSH_UP": 90,
    "SQUAT": 90,
    "DIP": 70,
    "PULL_UP": 50,
}

MIN_SECONDS_PER_REP = {
    "PUSH_UP": 0.4,
    "SQUAT": 0.4,
    "DIP": 0.5,
    "PULL_UP": 0.7,
}


@dataclass
class ScoredWorkout:
    workout: Workout
    verification: WorkoutVerification
    score: WorkoutScore
    scoring_version_label: str


def quantize(value: Decimal | float | int) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def resolve_exercise_by_code(db: AsyncSession, code: str) -> Exercise:
    result = await db.execute(select(Exercise).where(Exercise.code == code, Exercise.is_active.is_(True)))
    exercise = result.scalar_one_or_none()
    if exercise is None:
        raise ValidationError(f"Unknown or inactive exercise code: {code}", code="UNKNOWN_EXERCISE")
    return exercise


async def get_active_scoring_version(db: AsyncSession, *, at: datetime | None = None) -> ScoringVersion:
    now = at or datetime.now(timezone.utc)
    stmt = (
        select(ScoringVersion)
        .where(ScoringVersion.effective_from <= now)
        .where((ScoringVersion.effective_until.is_(None)) | (ScoringVersion.effective_until > now))
        .order_by(ScoringVersion.effective_from.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    version = result.scalar_one_or_none()
    if version is None:
        raise ValidationError(
            "No active scoring configuration. Seed scoring_versions first.",
            code="NO_SCORING_VERSION",
        )
    return version


async def get_points_per_rep(
    db: AsyncSession,
    scoring_version_id: UUID,
    exercise_id: UUID,
) -> Decimal:
    result = await db.execute(
        select(ScoringRule.points_per_rep).where(
            ScoringRule.scoring_version_id == scoring_version_id,
            ScoringRule.exercise_id == exercise_id,
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        raise ValidationError(
            "No scoring rule for this exercise in the active scoring version.",
            code="MISSING_SCORING_RULE",
        )
    return Decimal(row)


def validate_workout_plausibility(
    *,
    exercise_code: str,
    reported_reps: int,
    started_at: datetime,
    completed_at: datetime,
    duration_seconds: int,
) -> None:
    if reported_reps < 0:
        raise WorkoutValidationFailed("Repetition count cannot be negative.")
    if duration_seconds < 0:
        raise WorkoutValidationFailed("Duration cannot be negative.")
    if completed_at < started_at:
        raise WorkoutValidationFailed("Workout completion cannot precede start.")
    recorded_duration = max((completed_at - started_at).total_seconds(), 0)
    if abs(recorded_duration - duration_seconds) > 10:
        raise WorkoutValidationFailed("Session duration is inconsistent with its timestamps.")

    if reported_reps == 0:
        # 0 reps is fine; nothing to score
        return

    min_seconds = MIN_SECONDS_PER_REP.get(exercise_code, 0.3)
    if duration_seconds < min_seconds * reported_reps:
        raise WorkoutValidationFailed(
            "Reported repetitions exceed what is physically plausible for the given duration."
        )

    max_per_minute = MAX_REPS_PER_MINUTE.get(exercise_code, 120)
    minutes = max(duration_seconds / 60.0, 1 / 60.0)
    if reported_reps / minutes > max_per_minute:
        raise WorkoutValidationFailed(
            "Reported repetition rate exceeds the plausible maximum for this exercise."
        )


async def verify_and_score_workout(
    db: AsyncSession,
    workout: Workout,
    exercise: Exercise,
) -> ScoredWorkout:
    """Verify a submitted workout and persist its score + activity updates.

    The caller is responsible for commit/rollback.
    """
    # Current MVP verification: trust reported_reps when plausibility checks pass.
    # Future: use integrity_flags / confidence_summary to adjust verified_reps.
    verified_reps = workout.reported_reps

    scoring_version = await get_active_scoring_version(db, at=workout.completed_at)
    points_per_rep = await get_points_per_rep(db, scoring_version.id, exercise.id)
    performance_points = quantize(Decimal(verified_reps) * points_per_rep)

    now = datetime.now(timezone.utc)

    workout.verified_reps = verified_reps
    workout.status = "verified"

    verification = WorkoutVerification(
        workout_id=workout.id,
        verification_status="approved",
        verified_reps=verified_reps,
        verification_reason="Passed plausibility and integrity checks.",
        verified_at=now,
    )
    db.add(verification)

    score = WorkoutScore(
        workout_id=workout.id,
        user_id=workout.user_id,
        scoring_version_id=scoring_version.id,
        verified_reps=verified_reps,
        points_per_rep=points_per_rep,
        performance_points=performance_points,
    )
    db.add(score)

    await db.flush()

    await update_daily_activity(
        db,
        user_id=workout.user_id,
        workout=workout,
        exercise=exercise,
        points=performance_points,
    )

    await update_competition_aggregates(db, workout.user_id, workout.completed_at)

    await update_user_streak(db, workout.user_id, workout, exercise)

    return ScoredWorkout(
        workout=workout,
        verification=verification,
        score=score,
        scoring_version_label=scoring_version.version,
    )


async def update_daily_activity(
    db: AsyncSession,
    *,
    user_id: UUID,
    workout: Workout,
    exercise: Exercise,
    points: Decimal,
) -> DailyActivity:
    activity_date = local_date_for(workout.completed_at, workout.client_timezone or "UTC")
    now = datetime.now(timezone.utc)

    result = await db.execute(
        select(DailyActivity).where(
            DailyActivity.user_id == user_id,
            DailyActivity.activity_date == activity_date,
        )
    )
    activity = result.scalar_one_or_none()

    if activity is None:
        activity = DailyActivity(
            user_id=user_id,
            activity_date=activity_date,
            timezone=workout.client_timezone or "UTC",
            verified_workout_count=0,
            total_valid_reps=0,
            performance_points=Decimal("0"),
            distinct_exercises=0,
            is_qualifying_day=False,
            updated_at=now,
        )
        db.add(activity)

    activity.verified_workout_count += 1
    activity.total_valid_reps += workout.verified_reps or 0
    activity.performance_points = quantize(Decimal(activity.performance_points) + points)
    activity.distinct_exercises = await _count_distinct_exercises_on_date(
        db, user_id, activity_date
    )
    activity.updated_at = now
    activity.is_qualifying_day = (
        activity.total_valid_reps >= settings.QUALIFYING_DAY_MIN_REPS
        and activity.performance_points >= Decimal(settings.QUALIFYING_DAY_MIN_POINTS)
    )

    await db.flush()
    return activity


async def _count_distinct_exercises_on_date(
    db: AsyncSession, user_id: UUID, activity_date
) -> int:
    stmt = (
        select(func.count(func.distinct(Workout.exercise_id)))
        .where(
            Workout.user_id == user_id,
            Workout.status == "verified",
            func.date(Workout.completed_at) == activity_date,
        )
    )
    result = await db.execute(stmt)
    return int(result.scalar() or 0)


async def get_or_create_current_period(db: AsyncSession, moment: datetime | None = None) -> LeaderboardPeriod:
    starts_at, ends_at = week_bounds_utc(moment)
    result = await db.execute(
        select(LeaderboardPeriod).where(
            LeaderboardPeriod.period_type == "weekly",
            LeaderboardPeriod.starts_at == starts_at,
        )
    )
    period = result.scalar_one_or_none()
    if period is None:
        period = LeaderboardPeriod(
            period_type="weekly",
            starts_at=starts_at,
            ends_at=ends_at,
            status="active",
        )
        db.add(period)
        await db.flush()
    return period


async def update_competition_aggregates(
    db: AsyncSession,
    user_id: UUID,
    moment: datetime,
) -> None:
    period = await get_or_create_current_period(db, moment)

    # Sum verified performance points for this user within the period from WorkoutScore,
    # joined with Workout.completed_at inside the period.
    stmt = (
        select(
            func.coalesce(func.sum(WorkoutScore.performance_points), 0),
            func.count(func.distinct(Workout.exercise_id)),
        )
        .join(Workout, Workout.id == WorkoutScore.workout_id)
        .where(
            WorkoutScore.user_id == user_id,
            Workout.completed_at >= period.starts_at,
            Workout.completed_at < period.ends_at,
            Workout.status == "verified",
        )
    )
    res = await db.execute(stmt)
    total_points_raw, distinct_exercises = res.one()
    performance_points = quantize(Decimal(total_points_raw))

    # qualifying days in the period
    q_stmt = (
        select(func.count())
        .select_from(DailyActivity)
        .where(
            DailyActivity.user_id == user_id,
            DailyActivity.is_qualifying_day.is_(True),
            DailyActivity.activity_date >= period.starts_at.date(),
            DailyActivity.activity_date < period.ends_at.date(),
        )
    )
    qualifying_days = int((await db.execute(q_stmt)).scalar() or 0)

    bonuses = compute_bonuses(
        performance_points=performance_points,
        qualifying_days=qualifying_days,
        distinct_exercises=int(distinct_exercises or 0),
    )

    total_points = quantize(
        performance_points
        + bonuses["consistency"]
        + bonuses["diversity"]
        + bonuses["improvement"]
    )

    # Upsert global competition score
    await _upsert_competition_score(
        db,
        period_id=period.id,
        user_id=user_id,
        league_id=None,
        performance_points=performance_points,
        consistency=bonuses["consistency"],
        diversity=bonuses["diversity"],
        improvement=bonuses["improvement"],
        total=total_points,
        qualifying_days=qualifying_days,
    )

    # Upsert for each league the user actively belongs to
    league_rows = await db.execute(
        select(LeagueMember.league_id).where(
            LeagueMember.user_id == user_id,
            LeagueMember.membership_status == "active",
        )
    )
    for (league_id,) in league_rows.all():
        await _upsert_competition_score(
            db,
            period_id=period.id,
            user_id=user_id,
            league_id=league_id,
            performance_points=performance_points,
            consistency=bonuses["consistency"],
            diversity=bonuses["diversity"],
            improvement=bonuses["improvement"],
            total=total_points,
            qualifying_days=qualifying_days,
        )


async def _upsert_competition_score(
    db: AsyncSession,
    *,
    period_id: UUID,
    user_id: UUID,
    league_id: UUID | None,
    performance_points: Decimal,
    consistency: Decimal,
    diversity: Decimal,
    improvement: Decimal,
    total: Decimal,
    qualifying_days: int,
) -> None:
    now = datetime.now(timezone.utc)
    query = select(CompetitionScore).where(
        CompetitionScore.period_id == period_id,
        CompetitionScore.user_id == user_id,
    )
    if league_id is None:
        query = query.where(CompetitionScore.league_id.is_(None))
    else:
        query = query.where(CompetitionScore.league_id == league_id)

    result = await db.execute(query)
    row = result.scalar_one_or_none()
    if row is None:
        row = CompetitionScore(
            period_id=period_id,
            user_id=user_id,
            league_id=league_id,
            performance_points=performance_points,
            consistency_bonus=consistency,
            diversity_bonus=diversity,
            improvement_bonus=improvement,
            total_points=total,
            qualifying_days=qualifying_days,
            first_scored_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.performance_points = performance_points
        row.consistency_bonus = consistency
        row.diversity_bonus = diversity
        row.improvement_bonus = improvement
        row.total_points = total
        row.qualifying_days = qualifying_days
        if row.first_scored_at is None:
            row.first_scored_at = now
        row.updated_at = now

    await db.flush()


def compute_bonuses(
    *,
    performance_points: Decimal,
    qualifying_days: int,
    distinct_exercises: int,
    improvement_percentage: Decimal | None = None,
) -> dict[str, Decimal]:
    consistency_pct = _consistency_pct(qualifying_days)
    diversity_pct = _diversity_pct(distinct_exercises)
    improvement_pct = improvement_percentage or Decimal("0")

    # Cap each bonus per the PRD: consistency <= 10%, diversity <= 5%, improvement <= 5%
    consistency_pct = min(consistency_pct, Decimal("0.10"))
    diversity_pct = min(diversity_pct, Decimal("0.05"))
    improvement_pct = min(max(improvement_pct, Decimal("0")), Decimal("0.05"))

    consistency = quantize(performance_points * consistency_pct)
    diversity = quantize(performance_points * diversity_pct)
    improvement = quantize(performance_points * improvement_pct)

    # Combined bonus cap at 20% of performance points
    max_total = quantize(performance_points * Decimal("0.20"))
    combined = consistency + diversity + improvement
    if combined > max_total:
        # Scale down proportionally
        if combined > 0:
            scale = max_total / combined
            consistency = quantize(consistency * scale)
            diversity = quantize(diversity * scale)
            improvement = quantize(improvement * scale)

    return {"consistency": consistency, "diversity": diversity, "improvement": improvement}


def _consistency_pct(qualifying_days: int) -> Decimal:
    if qualifying_days >= 5:
        return Decimal("0.10")
    if qualifying_days == 4:
        return Decimal("0.07")
    if qualifying_days == 3:
        return Decimal("0.05")
    if qualifying_days == 2:
        return Decimal("0.02")
    return Decimal("0")


def _diversity_pct(distinct_exercises: int) -> Decimal:
    if distinct_exercises >= 3:
        return Decimal("0.05")
    if distinct_exercises == 2:
        return Decimal("0.02")
    return Decimal("0")


async def update_user_streak(
    db: AsyncSession,
    user_id: UUID,
    workout: Workout,
    exercise: Exercise,
) -> UserStreak:
    """Update the user's streak based on today's daily activity qualifying status."""
    activity_date = local_date_for(workout.completed_at, workout.client_timezone or "UTC")
    now = datetime.now(timezone.utc)

    result = await db.execute(
        select(DailyActivity).where(
            DailyActivity.user_id == user_id,
            DailyActivity.activity_date == activity_date,
        )
    )
    activity = result.scalar_one_or_none()
    if activity is None or not activity.is_qualifying_day:
        # Nothing changes
        streak_result = await db.execute(select(UserStreak).where(UserStreak.user_id == user_id))
        streak = streak_result.scalar_one_or_none()
        if streak is None:
            streak = UserStreak(
                user_id=user_id,
                current_streak=0,
                longest_streak=0,
                last_qualifying_date=None,
                updated_at=now,
            )
            db.add(streak)
        return streak

    streak_result = await db.execute(select(UserStreak).where(UserStreak.user_id == user_id))
    streak = streak_result.scalar_one_or_none()

    if streak is None:
        streak = UserStreak(
            user_id=user_id,
            current_streak=1,
            longest_streak=1,
            last_qualifying_date=activity_date,
            updated_at=now,
        )
        db.add(streak)
        return streak

    if streak.last_qualifying_date == activity_date:
        streak.updated_at = now
        return streak

    if streak.last_qualifying_date is not None:
        gap = (activity_date - streak.last_qualifying_date).days
        if gap == 1:
            streak.current_streak += 1
        elif gap > 1:
            streak.current_streak = 1
        # gap < 0 means this is historical / late submission: do not decrement
    else:
        streak.current_streak = 1

    if streak.current_streak > streak.longest_streak:
        streak.longest_streak = streak.current_streak

    streak.last_qualifying_date = activity_date
    streak.updated_at = now
    return streak
