from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.profile import UserProfile
from app.models.user import User
from app.schemas.user import UpdateProfileRequest, UserMeResponse, UserPublicProfile


async def get_me(db: AsyncSession, user: User) -> UserMeResponse:
    result = await db.execute(
        select(User).options(selectinload(User.profile)).where(User.id == user.id)
    )
    user_row = result.scalar_one()
    profile = user_row.profile
    return UserMeResponse(
        id=user_row.id,
        email=user_row.email,
        username=user_row.username,
        display_name=profile.display_name if profile else user_row.username,
        country_code=profile.country_code if profile else None,
        timezone=profile.timezone if profile else "UTC",
        preferred_language=profile.preferred_language if profile else "en",
        profile_picture_url=profile.profile_picture_url if profile else None,
        profile_visibility=profile.profile_visibility if profile else "public",
        account_status=user_row.account_status,
        created_at=user_row.created_at,
    )


async def update_me(
    db: AsyncSession, user: User, payload: UpdateProfileRequest
) -> UserMeResponse:
    result = await db.execute(
        select(UserProfile).where(UserProfile.user_id == user.id)
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        raise NotFoundError("Profile not found.")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(profile, field, value)

    await db.commit()
    return await get_me(db, user)


async def get_user_public_profile(
    db: AsyncSession, user_id: UUID
) -> UserPublicProfile:
    stmt = (
        select(User)
        .options(selectinload(User.profile))
        .where(User.id == user_id)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found.")
    profile = user.profile
    if profile is None or profile.profile_visibility == "private":
        raise ForbiddenError("This profile is private.")

    return UserPublicProfile(
        id=user.id,
        username=user.username,
        display_name=profile.display_name,
        profile_picture_url=profile.profile_picture_url,
        country_code=profile.country_code,
    )
