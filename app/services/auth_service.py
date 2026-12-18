from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ConflictError, ValidationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.notification import NotificationPreference
from app.models.profile import UserProfile
from app.models.user import RefreshToken, User
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserPublic,
)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _normalize_username(username: str) -> str:
    return username.strip().lower()


async def register_user(db: AsyncSession, payload: RegisterRequest) -> TokenPair:
    email = _normalize_email(payload.email)
    username = _normalize_username(payload.username)

    existing_email = await db.execute(select(User).where(User.email == email))
    if existing_email.scalar_one_or_none() is not None:
        raise ConflictError("An account with this email already exists.", code="EMAIL_TAKEN")

    existing_username = await db.execute(select(User).where(User.username == username))
    if existing_username.scalar_one_or_none() is not None:
        raise ConflictError("This username is already taken.", code="USERNAME_TAKEN")

    user = User(
        email=email,
        username=username,
        password_hash=hash_password(payload.password),
        account_status="active",
    )
    db.add(user)
    await db.flush()

    now = datetime.now(timezone.utc)

    profile = UserProfile(
        user_id=user.id,
        display_name=payload.display_name.strip(),
        timezone=payload.timezone or "UTC",
        preferred_language="en",
        profile_visibility="public",
    )
    db.add(profile)

    preferences = NotificationPreference(
        user_id=user.id,
        competition_updates=True,
        streak_reminders=True,
        achievement_updates=True,
        social_updates=True,
        updated_at=now,
    )
    db.add(preferences)

    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Account registration conflict.") from exc

    tokens = await _issue_tokens(db, user)
    await db.commit()
    return tokens


async def login_user(db: AsyncSession, payload: LoginRequest) -> TokenPair:
    email = _normalize_email(payload.email)
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AuthenticationError("Invalid email or password.", code="INVALID_CREDENTIALS")
    if user.account_status != "active" and user.account_status != "pending_verification":
        raise AuthenticationError("This account cannot sign in.", code="ACCOUNT_DISABLED")

    tokens = await _issue_tokens(db, user)
    await db.commit()
    return tokens


async def refresh_tokens(db: AsyncSession, payload: RefreshRequest) -> TokenPair:
    try:
        decoded = decode_token(payload.refresh_token)
    except Exception as exc:
        raise AuthenticationError("Invalid or expired refresh token.") from exc

    if decoded.get("type") != "refresh":
        raise AuthenticationError("Token is not a refresh token.")

    jti = decoded.get("jti")
    sub = decoded.get("sub")
    if not jti or not sub:
        raise AuthenticationError("Malformed refresh token.")

    try:
        user_id = UUID(sub)
    except (ValueError, TypeError) as exc:
        raise AuthenticationError("Invalid token subject.") from exc

    stored = await db.execute(
        select(RefreshToken).where(RefreshToken.jti == jti, RefreshToken.user_id == user_id)
    )
    record = stored.scalar_one_or_none()
    token_hash = hash_token(payload.refresh_token)

    if record is None or record.token_hash != token_hash:
        raise AuthenticationError("Refresh token not recognized.")
    if record.revoked_at is not None:
        raise AuthenticationError("Refresh token has been revoked.")
    if record.expires_at <= datetime.now(timezone.utc):
        raise AuthenticationError("Refresh token has expired.")

    user_row = await db.execute(select(User).where(User.id == user_id))
    user = user_row.scalar_one_or_none()
    if user is None:
        raise AuthenticationError("User no longer exists.")

    # Rotate the refresh token: revoke the old one, issue new pair.
    record.revoked_at = datetime.now(timezone.utc)
    tokens = await _issue_tokens(db, user)
    await db.commit()
    return tokens


async def logout(db: AsyncSession, payload: LogoutRequest) -> None:
    try:
        decoded = decode_token(payload.refresh_token)
    except Exception:
        return  # fail silently; logout is best-effort

    jti = decoded.get("jti")
    if not jti:
        return

    result = await db.execute(select(RefreshToken).where(RefreshToken.jti == jti))
    record = result.scalar_one_or_none()
    if record is not None and record.revoked_at is None:
        record.revoked_at = datetime.now(timezone.utc)
        await db.commit()


async def _issue_tokens(db: AsyncSession, user: User) -> TokenPair:
    access_token, _ = create_access_token(user.id)
    refresh_token, refresh_expires, jti = create_refresh_token(user.id)

    record = RefreshToken(
        user_id=user.id,
        jti=jti,
        token_hash=hash_token(refresh_token),
        expires_at=refresh_expires,
    )
    db.add(record)

    profile_row = await db.execute(
        select(UserProfile.display_name).where(UserProfile.user_id == user.id)
    )
    display_name = profile_row.scalar_one_or_none() or user.username

    return TokenPair(
        user=UserPublic(
            id=user.id,
            email=user.email,
            username=user.username,
            display_name=display_name,
        ),
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
