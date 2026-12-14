"""Unit tests for the scoring engine's pure functions (no DB)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.exceptions import WorkoutValidationFailed
from app.services.scoring_service import (
    _consistency_pct,
    _diversity_pct,
    compute_bonuses,
    quantize,
    validate_workout_plausibility,
)


def test_consistency_schedule():
    assert _consistency_pct(0) == Decimal("0")
    assert _consistency_pct(1) == Decimal("0")
    assert _consistency_pct(2) == Decimal("0.02")
    assert _consistency_pct(3) == Decimal("0.05")
    assert _consistency_pct(4) == Decimal("0.07")
    assert _consistency_pct(5) == Decimal("0.10")
    assert _consistency_pct(7) == Decimal("0.10")


def test_diversity_schedule():
    assert _diversity_pct(0) == Decimal("0")
    assert _diversity_pct(1) == Decimal("0")
    assert _diversity_pct(2) == Decimal("0.02")
    assert _diversity_pct(3) == Decimal("0.05")
    assert _diversity_pct(4) == Decimal("0.05")


def test_bonuses_capped_at_20_percent():
    bonuses = compute_bonuses(
        performance_points=Decimal("1000"),
        qualifying_days=5,
        distinct_exercises=4,
        improvement_percentage=Decimal("0.05"),
    )
    total_bonus = bonuses["consistency"] + bonuses["diversity"] + bonuses["improvement"]
    assert total_bonus <= Decimal("200.00")
    # Full stack: 10 + 5 + 5 = 20%
    assert bonuses["consistency"] == Decimal("100.00")
    assert bonuses["diversity"] == Decimal("50.00")
    assert bonuses["improvement"] == Decimal("50.00")


def test_bonuses_when_single_exercise_no_diversity():
    bonuses = compute_bonuses(
        performance_points=Decimal("80"),
        qualifying_days=1,
        distinct_exercises=1,
    )
    assert bonuses["consistency"] == Decimal("0.00")
    assert bonuses["diversity"] == Decimal("0.00")
    assert bonuses["improvement"] == Decimal("0.00")


def test_bonuses_three_days_two_exercises():
    bonuses = compute_bonuses(
        performance_points=Decimal("200"),
        qualifying_days=3,
        distinct_exercises=2,
    )
    # consistency 5%, diversity 2%, no improvement
    assert bonuses["consistency"] == Decimal("10.00")
    assert bonuses["diversity"] == Decimal("4.00")
    assert bonuses["improvement"] == Decimal("0.00")


def test_quantize_rounds_half_up():
    assert quantize(Decimal("0.125")) == Decimal("0.13")
    assert quantize(Decimal("0.124")) == Decimal("0.12")
    assert quantize(0.5) == Decimal("0.50")


def test_plausibility_rejects_absurd_rate():
    start = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    end = start + timedelta(seconds=30)
    with pytest.raises(WorkoutValidationFailed):
        # 200 push-ups in 30s => 400/min, way above 90 cap
        validate_workout_plausibility(
            exercise_code="PUSH_UP",
            reported_reps=200,
            started_at=start,
            completed_at=end,
            duration_seconds=30,
        )


def test_plausibility_accepts_reasonable_workout():
    start = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    end = start + timedelta(seconds=60)
    # should not raise
    validate_workout_plausibility(
        exercise_code="PUSH_UP",
        reported_reps=20,
        started_at=start,
        completed_at=end,
        duration_seconds=60,
    )


def test_plausibility_rejects_completed_before_start():
    start = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    end = start - timedelta(seconds=1)
    with pytest.raises(WorkoutValidationFailed):
        validate_workout_plausibility(
            exercise_code="PUSH_UP",
            reported_reps=1,
            started_at=start,
            completed_at=end,
            duration_seconds=0,
        )


def test_plausibility_zero_reps_is_fine():
    start = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    end = start + timedelta(seconds=10)
    # zero reps should not raise plausibility
    validate_workout_plausibility(
        exercise_code="PUSH_UP",
        reported_reps=0,
        started_at=start,
        completed_at=end,
        duration_seconds=10,
    )
