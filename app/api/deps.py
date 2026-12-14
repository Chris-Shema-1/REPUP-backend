from typing import Annotated, AsyncGenerator
from uuid import UUID

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, ForbiddenError
from app.core.security import decode_token
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


async def get_session(db: AsyncSession = Depends(get_db)) -> AsyncGenerator[AsyncSession, None]:
    yield db


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Missing authorization token.")
    try:
        payload = decode_token(credentials.credentials)
    except Exception:
        raise AuthenticationError("Invalid or expired token.")

    if payload.get("type") != "access":
        raise AuthenticationError("Invalid token type.")

    sub = payload.get("sub")
    if not sub:
        raise AuthenticationError("Invalid token payload.")

    try:
        user_id = UUID(sub)
    except (ValueError, TypeError):
        raise AuthenticationError("Invalid token subject.")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise AuthenticationError("User no longer exists.")
    if user.account_status == "suspended":
        raise ForbiddenError("This account is suspended.")
    if user.account_status == "deactivated":
        raise ForbiddenError("This account is deactivated.")

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[AsyncSession, Depends(get_db)]


def get_idempotency_key(
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> str | None:
    return idempotency_key
