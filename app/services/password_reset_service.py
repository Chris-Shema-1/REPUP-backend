import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.email import get_email_sender
from app.core.exceptions import InvalidResetTokenError
from app.core.security import generate_opaque_token, hash_password, hash_token
from app.models.user import PasswordResetToken, RefreshToken, User
from app.schemas.auth import ForgotPasswordRequest, ResetPasswordRequest

logger = logging.getLogger("app.password_reset")

_background_tasks: set[asyncio.Task] = set()


def _normalize_email(email: str) -> str:
    return email.strip().lower()


async def _deliver_reset_email(to: str, subject: str, body_text: str) -> None:
    try:
        await get_email_sender().send(to, subject, body_text)
    except Exception:
        logger.exception("Failed to send password reset email")


def _dispatch_reset_email(to: str, subject: str, body_text: str) -> None:
    task = asyncio.create_task(_deliver_reset_email(to, subject, body_text))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


async def request_password_reset(db: AsyncSession, payload: ForgotPasswordRequest) -> None:
    email = _normalize_email(payload.email)
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        return

    now = datetime.now(timezone.utc)

    await db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )

    raw_token = generate_opaque_token()
    token = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_TTL_MINUTES),
    )
    db.add(token)
    await db.commit()

    reset_link = f"{settings.FRONTEND_URL}/reset-password?token={raw_token}"
    _dispatch_reset_email(
        user.email,
        "Reset your UP password",
        f"Use this link to reset your password: {reset_link}",
    )


async def confirm_password_reset(db: AsyncSession, payload: ResetPasswordRequest) -> None:
    now = datetime.now(timezone.utc)
    token_hash = hash_token(payload.token)

    result = await db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
    )
    token = result.scalar_one_or_none()
    if token is None:
        raise InvalidResetTokenError()

    user_result = await db.execute(select(User).where(User.id == token.user_id))
    user = user_result.scalar_one()

    user.password_hash = hash_password(payload.new_password)
    token.used_at = now

    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )

    await db.commit()
