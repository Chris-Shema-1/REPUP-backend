from fastapi import APIRouter, status

from app.api.deps import DbSession
from app.core.response import success_response
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
)
from app.services import auth_service

router = APIRouter()


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: DbSession):
    tokens = await auth_service.register_user(db, payload)
    return success_response(tokens.model_dump())


@router.post("/login")
async def login(payload: LoginRequest, db: DbSession):
    tokens = await auth_service.login_user(db, payload)
    return success_response(tokens.model_dump())


@router.post("/refresh")
async def refresh(payload: RefreshRequest, db: DbSession):
    tokens = await auth_service.refresh_tokens(db, payload)
    return success_response(tokens.model_dump())


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(payload: LogoutRequest, db: DbSession):
    await auth_service.logout(db, payload)
    return success_response({"logged_out": True})
