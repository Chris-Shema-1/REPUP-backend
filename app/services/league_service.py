import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.league import League, LeagueInvitation, LeagueMember
from app.models.profile import UserProfile
from app.models.user import User
from app.schemas.league import (
    InvitationCreateRequest,
    InvitationResponse,
    JoinLeagueRequest,
    LeagueCreateRequest,
    LeagueMemberResponse,
    LeagueResponse,
)


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _generate_invite_code() -> str:
    return secrets.token_urlsafe(16)


async def create_league(
    db: AsyncSession, owner_id: UUID, payload: LeagueCreateRequest
) -> LeagueResponse:
    now = datetime.now(timezone.utc)

    league = League(
        name=payload.name.strip(),
        description=payload.description,
        owner_id=owner_id,
        member_limit=payload.member_limit,
        status="active",
    )
    db.add(league)
    await db.flush()

    membership = LeagueMember(
        league_id=league.id,
        user_id=owner_id,
        role="owner",
        membership_status="active",
        joined_at=now,
    )
    db.add(membership)

    await db.commit()

    return LeagueResponse(
        id=league.id,
        name=league.name,
        description=league.description,
        owner_id=league.owner_id,
        member_limit=league.member_limit,
        status=league.status,
        created_at=league.created_at,
        member_count=1,
    )


async def list_my_leagues(db: AsyncSession, user_id: UUID) -> list[LeagueResponse]:
    stmt = (
        select(League, func.count(LeagueMember.id).label("member_count"))
        .join(LeagueMember, LeagueMember.league_id == League.id)
        .where(
            League.id.in_(
                select(LeagueMember.league_id).where(
                    LeagueMember.user_id == user_id,
                    LeagueMember.membership_status == "active",
                )
            )
        )
        .group_by(League.id)
        .order_by(League.created_at.desc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        LeagueResponse(
            id=league.id,
            name=league.name,
            description=league.description,
            owner_id=league.owner_id,
            member_limit=league.member_limit,
            status=league.status,
            created_at=league.created_at,
            member_count=int(member_count or 0),
        )
        for league, member_count in rows
    ]


async def get_league(db: AsyncSession, user_id: UUID, league_id: UUID) -> LeagueResponse:
    league = await _get_league_or_404(db, league_id)
    await _require_member(db, user_id, league_id)

    count = int(
        (
            await db.execute(
                select(func.count()).select_from(LeagueMember).where(
                    LeagueMember.league_id == league_id,
                    LeagueMember.membership_status == "active",
                )
            )
        ).scalar()
        or 0
    )
    return LeagueResponse(
        id=league.id,
        name=league.name,
        description=league.description,
        owner_id=league.owner_id,
        member_limit=league.member_limit,
        status=league.status,
        created_at=league.created_at,
        member_count=count,
    )


async def list_members(
    db: AsyncSession, user_id: UUID, league_id: UUID
) -> list[LeagueMemberResponse]:
    await _require_member(db, user_id, league_id)

    stmt = (
        select(LeagueMember, User.username, UserProfile.display_name)
        .join(User, User.id == LeagueMember.user_id)
        .join(UserProfile, UserProfile.user_id == User.id)
        .where(
            LeagueMember.league_id == league_id,
            LeagueMember.membership_status == "active",
        )
        .order_by(LeagueMember.joined_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        LeagueMemberResponse(
            user_id=member.user_id,
            username=username,
            display_name=display_name,
            role=member.role,
            membership_status=member.membership_status,
            joined_at=member.joined_at,
        )
        for member, username, display_name in rows
    ]


async def create_invitation(
    db: AsyncSession, user_id: UUID, league_id: UUID, payload: InvitationCreateRequest
) -> InvitationResponse:
    league = await _get_league_or_404(db, league_id)
    membership = await _require_member(db, user_id, league_id)
    if membership.role not in {"owner", "admin"}:
        raise ForbiddenError("Only league owners or admins can create invitations.")

    code = _generate_invite_code()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)

    invite = LeagueInvitation(
        league_id=league.id,
        invited_by=user_id,
        invite_code_hash=_hash_code(code),
        expires_at=expires_at,
        status="pending",
    )
    db.add(invite)
    await db.commit()

    return InvitationResponse(invitation_code=code, expires_at=expires_at)


async def join_league(
    db: AsyncSession, user_id: UUID, payload: JoinLeagueRequest
) -> LeagueResponse:
    code_hash = _hash_code(payload.invitation_code.strip())
    now = datetime.now(timezone.utc)

    invite_row = await db.execute(
        select(LeagueInvitation).where(LeagueInvitation.invite_code_hash == code_hash)
    )
    invite = invite_row.scalar_one_or_none()
    if invite is None or invite.status != "pending":
        raise ValidationError("Invitation code is invalid.", code="INVALID_INVITATION")
    if invite.expires_at <= now:
        invite.status = "expired"
        await db.commit()
        raise ValidationError("Invitation code has expired.", code="EXPIRED_INVITATION")

    league = await _get_league_or_404(db, invite.league_id)
    if league.status != "active":
        raise ValidationError("League is not open to new members.", code="LEAGUE_INACTIVE")

    existing = await db.execute(
        select(LeagueMember).where(
            LeagueMember.league_id == league.id,
            LeagueMember.user_id == user_id,
        )
    )
    row = existing.scalar_one_or_none()
    if row is not None and row.membership_status == "active":
        raise ConflictError("You are already a member of this league.", code="ALREADY_MEMBER")

    member_count = int(
        (
            await db.execute(
                select(func.count()).select_from(LeagueMember).where(
                    LeagueMember.league_id == league.id,
                    LeagueMember.membership_status == "active",
                )
            )
        ).scalar()
        or 0
    )
    if member_count >= league.member_limit:
        raise ConflictError("This league is at capacity.", code="LEAGUE_FULL")

    if row is None:
        db.add(
            LeagueMember(
                league_id=league.id,
                user_id=user_id,
                role="member",
                membership_status="active",
                joined_at=now,
            )
        )
    else:
        row.membership_status = "active"
        row.joined_at = now
        row.role = "member"

    invite.status = "accepted"
    invite.accepted_at = now
    await db.commit()

    return LeagueResponse(
        id=league.id,
        name=league.name,
        description=league.description,
        owner_id=league.owner_id,
        member_limit=league.member_limit,
        status=league.status,
        created_at=league.created_at,
        member_count=member_count + 1,
    )


async def leave_league(db: AsyncSession, user_id: UUID, league_id: UUID) -> None:
    league = await _get_league_or_404(db, league_id)
    membership = await _require_member(db, user_id, league_id)

    if membership.role == "owner":
        raise ConflictError(
            "Owners cannot leave their own league. Transfer ownership first.",
            code="OWNER_CANNOT_LEAVE",
        )

    membership.membership_status = "left"
    await db.commit()


async def _get_league_or_404(db: AsyncSession, league_id: UUID) -> League:
    league = (await db.execute(select(League).where(League.id == league_id))).scalar_one_or_none()
    if league is None:
        raise NotFoundError("League not found.")
    return league


async def _require_member(db: AsyncSession, user_id: UUID, league_id: UUID) -> LeagueMember:
    stmt = select(LeagueMember).where(
        LeagueMember.league_id == league_id,
        LeagueMember.user_id == user_id,
        LeagueMember.membership_status == "active",
    )
    member = (await db.execute(stmt)).scalar_one_or_none()
    if member is None:
        raise ForbiddenError("You are not a member of this league.")
    return member
