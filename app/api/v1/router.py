from fastapi import APIRouter

from app.api.v1.endpoints import (
    achievements,
    activity,
    auth,
    exercises,
    leaderboards,
    leagues,
    notifications,
    streaks,
    users,
    workouts,
)

api_v1_router = APIRouter()

api_v1_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_v1_router.include_router(users.router, prefix="/users", tags=["users"])
api_v1_router.include_router(exercises.router, prefix="/exercises", tags=["exercises"])
api_v1_router.include_router(workouts.router, prefix="/workouts", tags=["workouts"])
api_v1_router.include_router(leaderboards.router, prefix="/leaderboards", tags=["leaderboards"])
api_v1_router.include_router(leagues.router, prefix="/leagues", tags=["leagues"])
api_v1_router.include_router(streaks.router, prefix="/streaks", tags=["streaks"])
api_v1_router.include_router(activity.router, prefix="/activity", tags=["activity"])
api_v1_router.include_router(achievements.router, prefix="/achievements", tags=["achievements"])
api_v1_router.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
