"""Seed database with initial exercises, scoring configuration, and achievements.

Usage:
    python -m app.scripts.seed
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.achievement import Achievement
from app.models.exercise import Exercise
from app.models.scoring import ScoringRule, ScoringVersion


EXERCISES = [
    {"code": "PUSH_UP", "name": "Push-up", "description": "Classic push-up"},
    {"code": "SQUAT", "name": "Squat", "description": "Bodyweight squat"},
    {"code": "DIP", "name": "Dip", "description": "Parallel bar / bench dip"},
    {"code": "PULL_UP", "name": "Pull-up", "description": "Overhand pull-up"},
]

EXERCISE_WEIGHTS = {
    "PUSH_UP": Decimal("1.00"),
    "SQUAT": Decimal("0.50"),
    "DIP": Decimal("1.50"),
    "PULL_UP": Decimal("2.00"),
}


ACHIEVEMENTS = [
    {
        "code": "FIRST_WORKOUT",
        "name": "First Steps",
        "description": "Complete your first verified workout.",
        "category": "milestone",
        "criteria": {"workouts_verified": 1},
    },
    {
        "code": "TEN_WORKOUTS",
        "name": "Getting Started",
        "description": "Complete 10 verified workouts.",
        "category": "milestone",
        "criteria": {"workouts_verified": 10},
    },
    {
        "code": "HUNDRED_WORKOUTS",
        "name": "Centurion",
        "description": "Complete 100 verified workouts.",
        "category": "milestone",
        "criteria": {"workouts_verified": 100},
    },
    {
        "code": "STREAK_3",
        "name": "Three in a Row",
        "description": "Maintain a 3-day streak.",
        "category": "consistency",
        "criteria": {"streak_days": 3},
    },
    {
        "code": "STREAK_7",
        "name": "Week-Long Warrior",
        "description": "Maintain a 7-day streak.",
        "category": "consistency",
        "criteria": {"streak_days": 7},
    },
    {
        "code": "STREAK_30",
        "name": "Month-Long Legend",
        "description": "Maintain a 30-day streak.",
        "category": "consistency",
        "criteria": {"streak_days": 30},
    },
    {
        "code": "DIVERSITY_ALL_FOUR",
        "name": "Well Rounded",
        "description": "Perform all four supported exercises in one week.",
        "category": "diversity",
        "criteria": {"distinct_exercises_week": 4},
    },
    {
        "code": "PR_PUSH_UP_50",
        "name": "Push-up PR: 50",
        "description": "Record 50 verified push-ups in a single workout.",
        "category": "personal_record",
        "criteria": {"exercise_code": "PUSH_UP", "min_verified_reps": 50},
    },
    {
        "code": "PR_SQUAT_100",
        "name": "Squat PR: 100",
        "description": "Record 100 verified squats in a single workout.",
        "category": "personal_record",
        "criteria": {"exercise_code": "SQUAT", "min_verified_reps": 100},
    },
]


async def seed_exercises(db: AsyncSession) -> dict[str, Exercise]:
    existing = (await db.execute(select(Exercise))).scalars().all()
    by_code = {e.code: e for e in existing}
    for item in EXERCISES:
        if item["code"] in by_code:
            continue
        exercise = Exercise(
            code=item["code"],
            name=item["name"],
            description=item["description"],
            is_active=True,
        )
        db.add(exercise)
        by_code[item["code"]] = exercise
    await db.flush()
    return by_code


async def seed_scoring(db: AsyncSession, exercises: dict[str, Exercise]) -> None:
    existing = (
        await db.execute(select(ScoringVersion).where(ScoringVersion.version == "1.0"))
    ).scalar_one_or_none()
    if existing is not None:
        return

    version = ScoringVersion(
        version="1.0",
        consistency_rules={
            "schedule": {
                "1": 0.0,
                "2": 0.02,
                "3": 0.05,
                "4": 0.07,
                "5": 0.10,
            },
            "max_pct": 0.10,
        },
        diversity_rules={
            "schedule": {"1": 0.0, "2": 0.02, "3": 0.05, "4": 0.05},
            "max_pct": 0.05,
        },
        improvement_rules={"max_pct": 0.05, "baseline_weeks": 4},
        maximum_bonus_percentage=Decimal("20.00"),
        effective_from=datetime(2026, 1, 1, tzinfo=timezone.utc),
        effective_until=None,
    )
    db.add(version)
    await db.flush()

    for code, weight in EXERCISE_WEIGHTS.items():
        exercise = exercises.get(code)
        if exercise is None:
            continue
        db.add(
            ScoringRule(
                scoring_version_id=version.id,
                exercise_id=exercise.id,
                points_per_rep=weight,
            )
        )
    await db.flush()


async def seed_achievements(db: AsyncSession) -> None:
    existing_codes = {
        row for row in (await db.execute(select(Achievement.code))).scalars().all()
    }
    for item in ACHIEVEMENTS:
        if item["code"] in existing_codes:
            continue
        db.add(
            Achievement(
                code=item["code"],
                name=item["name"],
                description=item["description"],
                category=item["category"],
                criteria=item["criteria"],
                is_active=True,
            )
        )
    await db.flush()


async def main() -> None:
    async with AsyncSessionLocal() as db:
        exercises = await seed_exercises(db)
        await seed_scoring(db, exercises)
        await seed_achievements(db)
        await db.commit()
        print("Seed complete.")


if __name__ == "__main__":
    asyncio.run(main())
