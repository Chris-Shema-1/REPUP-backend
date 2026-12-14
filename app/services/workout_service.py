import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ConflictError, NotFoundError
from app.core.response import PaginationMeta, PaginationParams
from app.models.exercise import Exercise
from app.models.idempotency import IdempotencyRecord
from app.models.scoring import WorkoutScore
from app.models.workout import Workout
from app.schemas.workout import (
    WorkoutResponse,
    WorkoutScoreResponse,
    WorkoutSubmitRequest,
    WorkoutSummaryResponse,
)
from app.services.scoring_service import (
    resolve_exercise_by_code,
    validate_workout_plausibility,
    verify_and_score_workout,
)


def _hash_payload(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode("utf-8")).hexdigest()


async def submit_workout(
    db: AsyncSession,
    user_id: UUID,
    payload: WorkoutSubmitRequest,
    idempotency_key: str | None,
) -> WorkoutResponse:
    payload_dict = payload.model_dump(mode="json")
    request_hash = _hash_payload(payload_dict)

    if idempotency_key:
        stored = await _load_idempotency(db, user_id, idempotency_key)
        if stored is not None:
            if stored.request_hash != request_hash:
                raise ConflictError(
                    "Idempotency-Key already used with a different request payload.",
                    code="IDEMPOTENCY_KEY_MISMATCH",
                )
            return WorkoutResponse.model_validate(stored.response_payload)

    if payload.client_workout_id:
        existing = await db.execute(
            select(Workout).where(
                Workout.user_id == user_id,
                Workout.client_workout_id == payload.client_workout_id,
            )
        )
        existing_workout = existing.scalar_one_or_none()
        if existing_workout is not None:
            response = await _workout_to_response(db, existing_workout)
            if idempotency_key:
                await _store_idempotency(
                    db,
                    user_id,
                    idempotency_key,
                    request_hash,
                    response.model_dump(mode="json"),
                    status_code=200,
                )
                await db.commit()
            return response

    # Normalize timestamps to UTC
    started_at = _ensure_utc(payload.started_at)
    completed_at = _ensure_utc(payload.completed_at)

    validate_workout_plausibility(
        exercise_code=payload.exercise_code,
        reported_reps=payload.reported_reps,
        started_at=started_at,
        completed_at=completed_at,
        duration_seconds=payload.duration_seconds,
    )

    exercise = await resolve_exercise_by_code(db, payload.exercise_code)

    workout = Workout(
        user_id=user_id,
        exercise_id=exercise.id,
        client_workout_id=payload.client_workout_id,
        reported_reps=payload.reported_reps,
        started_at=started_at,
        completed_at=completed_at,
        duration_seconds=payload.duration_seconds,
        client_timezone=payload.client_timezone or "UTC",
        model_version=payload.model_version,
        config_version=payload.config_version,
        app_version=payload.app_version,
        device_metadata=payload.integrity_metadata,
        status="submitted",
    )
    db.add(workout)
    await db.flush()

    scored = await verify_and_score_workout(db, workout, exercise)

    response = WorkoutResponse(
        id=workout.id,
        exercise_code=exercise.code,
        status=workout.status,
        reported_reps=workout.reported_reps,
        verified_reps=workout.verified_reps,
        started_at=workout.started_at,
        completed_at=workout.completed_at,
        duration_seconds=workout.duration_seconds,
        performance_points=scored.score.performance_points,
        scoring_version=scored.scoring_version_label,
        created_at=workout.created_at,
    )

    if idempotency_key:
        await _store_idempotency(
            db,
            user_id,
            idempotency_key,
            request_hash,
            response.model_dump(mode="json"),
            status_code=201,
        )

    await db.commit()
    return response


async def list_workouts(
    db: AsyncSession, user_id: UUID, pagination: PaginationParams
) -> tuple[list[WorkoutSummaryResponse], PaginationMeta]:
    total_stmt = select(func.count(Workout.id)).where(Workout.user_id == user_id)
    total = int((await db.execute(total_stmt)).scalar() or 0)

    stmt = (
        select(Workout, Exercise.code, WorkoutScore.performance_points)
        .join(Exercise, Exercise.id == Workout.exercise_id)
        .join(WorkoutScore, WorkoutScore.workout_id == Workout.id, isouter=True)
        .where(Workout.user_id == user_id)
        .order_by(desc(Workout.completed_at))
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    rows = (await db.execute(stmt)).all()
    items = [
        WorkoutSummaryResponse(
            id=workout.id,
            exercise_code=code,
            status=workout.status,
            verified_reps=workout.verified_reps,
            reported_reps=workout.reported_reps,
            performance_points=points,
            completed_at=workout.completed_at,
        )
        for workout, code, points in rows
    ]
    return items, pagination.meta(total)


async def get_workout(db: AsyncSession, user_id: UUID, workout_id: UUID) -> WorkoutResponse:
    stmt = (
        select(Workout)
        .options(selectinload(Workout.score), selectinload(Workout.verification))
        .where(Workout.id == workout_id, Workout.user_id == user_id)
    )
    workout = (await db.execute(stmt)).scalar_one_or_none()
    if workout is None:
        raise NotFoundError("Workout not found.")
    return await _workout_to_response(db, workout)


async def get_workout_score(
    db: AsyncSession, user_id: UUID, workout_id: UUID
) -> WorkoutScoreResponse:
    stmt = (
        select(WorkoutScore, Exercise.code)
        .join(Workout, Workout.id == WorkoutScore.workout_id)
        .join(Exercise, Exercise.id == Workout.exercise_id)
        .where(WorkoutScore.workout_id == workout_id, WorkoutScore.user_id == user_id)
    )
    row = (await db.execute(stmt)).one_or_none()
    if row is None:
        raise NotFoundError("Score not found for this workout.")
    score, code = row

    from app.models.scoring import ScoringVersion

    version_label = (
        await db.execute(
            select(ScoringVersion.version).where(ScoringVersion.id == score.scoring_version_id)
        )
    ).scalar_one()

    return WorkoutScoreResponse(
        workout_id=score.workout_id,
        exercise_code=code,
        verified_reps=score.verified_reps,
        points_per_rep=score.points_per_rep,
        performance_points=score.performance_points,
        scoring_version=version_label,
    )


async def _workout_to_response(db: AsyncSession, workout: Workout) -> WorkoutResponse:
    code_row = await db.execute(select(Exercise.code).where(Exercise.id == workout.exercise_id))
    code = code_row.scalar_one()

    score_stmt = select(WorkoutScore).where(WorkoutScore.workout_id == workout.id)
    score = (await db.execute(score_stmt)).scalar_one_or_none()

    performance_points: Decimal | None = None
    version_label: str | None = None
    if score is not None:
        performance_points = score.performance_points
        from app.models.scoring import ScoringVersion

        version_label = (
            await db.execute(
                select(ScoringVersion.version).where(ScoringVersion.id == score.scoring_version_id)
            )
        ).scalar_one()

    return WorkoutResponse(
        id=workout.id,
        exercise_code=code,
        status=workout.status,
        reported_reps=workout.reported_reps,
        verified_reps=workout.verified_reps,
        started_at=workout.started_at,
        completed_at=workout.completed_at,
        duration_seconds=workout.duration_seconds,
        performance_points=performance_points,
        scoring_version=version_label,
        created_at=workout.created_at,
    )


async def _load_idempotency(
    db: AsyncSession, user_id: UUID, key: str
) -> IdempotencyRecord | None:
    stmt = select(IdempotencyRecord).where(
        IdempotencyRecord.user_id == user_id,
        IdempotencyRecord.scope == "workout_submit",
        IdempotencyRecord.key == key,
    )
    record = (await db.execute(stmt)).scalar_one_or_none()
    if record is None:
        return None
    if record.expires_at <= datetime.now(timezone.utc):
        await db.delete(record)
        await db.flush()
        return None
    return record


async def _store_idempotency(
    db: AsyncSession,
    user_id: UUID,
    key: str,
    request_hash: str,
    response_payload: dict,
    status_code: int,
) -> None:
    expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
    record = IdempotencyRecord(
        user_id=user_id,
        scope="workout_submit",
        key=key,
        request_hash=request_hash,
        response_payload=response_payload,
        status_code=status_code,
        expires_at=expires_at,
    )
    db.add(record)
    await db.flush()


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
