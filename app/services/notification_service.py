from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.response import PaginationMeta, PaginationParams
from app.models.notification import Notification, NotificationPreference
from app.schemas.notification import (
    NotificationPreferenceResponse,
    NotificationPreferenceUpdate,
    NotificationResponse,
)


async def list_notifications(
    db: AsyncSession, user_id: UUID, pagination: PaginationParams
) -> tuple[list[NotificationResponse], PaginationMeta]:
    total = int(
        (
            await db.execute(
                select(func.count()).select_from(Notification).where(Notification.user_id == user_id)
            )
        ).scalar()
        or 0
    )

    stmt = (
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    )
    rows = (await db.execute(stmt)).scalars().all()
    items = [
        NotificationResponse(
            id=n.id,
            notification_type=n.notification_type,
            title=n.title,
            message=n.message,
            reference_type=n.reference_type,
            reference_id=n.reference_id,
            read_at=n.read_at,
            created_at=n.created_at,
        )
        for n in rows
    ]
    return items, pagination.meta(total)


async def mark_notification_read(
    db: AsyncSession, user_id: UUID, notification_id: UUID
) -> NotificationResponse:
    stmt = select(Notification).where(
        Notification.id == notification_id, Notification.user_id == user_id
    )
    notification = (await db.execute(stmt)).scalar_one_or_none()
    if notification is None:
        raise NotFoundError("Notification not found.")
    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        await db.commit()
    return NotificationResponse(
        id=notification.id,
        notification_type=notification.notification_type,
        title=notification.title,
        message=notification.message,
        reference_type=notification.reference_type,
        reference_id=notification.reference_id,
        read_at=notification.read_at,
        created_at=notification.created_at,
    )


async def get_preferences(db: AsyncSession, user_id: UUID) -> NotificationPreferenceResponse:
    stmt = select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    prefs = (await db.execute(stmt)).scalar_one_or_none()
    if prefs is None:
        return NotificationPreferenceResponse(
            competition_updates=True,
            streak_reminders=True,
            achievement_updates=True,
            social_updates=True,
            quiet_hours_start=None,
            quiet_hours_end=None,
        )
    return NotificationPreferenceResponse(
        competition_updates=prefs.competition_updates,
        streak_reminders=prefs.streak_reminders,
        achievement_updates=prefs.achievement_updates,
        social_updates=prefs.social_updates,
        quiet_hours_start=prefs.quiet_hours_start,
        quiet_hours_end=prefs.quiet_hours_end,
    )


async def update_preferences(
    db: AsyncSession, user_id: UUID, payload: NotificationPreferenceUpdate
) -> NotificationPreferenceResponse:
    stmt = select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    prefs = (await db.execute(stmt)).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if prefs is None:
        prefs = NotificationPreference(
            user_id=user_id,
            competition_updates=True,
            streak_reminders=True,
            achievement_updates=True,
            social_updates=True,
            updated_at=now,
        )
        db.add(prefs)

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(prefs, field, value)
    prefs.updated_at = now

    await db.commit()
    return await get_preferences(db, user_id)
