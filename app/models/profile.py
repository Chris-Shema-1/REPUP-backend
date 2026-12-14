import uuid

from sqlalchemy import CHAR, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models._mixins import TimestampMixin, UUIDPKMixin


class UserProfile(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "user_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(String(60), nullable=False)
    profile_picture_url: Mapped[str | None] = mapped_column(Text)
    country_code: Mapped[str | None] = mapped_column(CHAR(2))
    timezone: Mapped[str] = mapped_column(String(100), nullable=False, default="UTC")
    preferred_language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    profile_visibility: Mapped[str] = mapped_column(String(20), nullable=False, default="public")

    user: Mapped["User"] = relationship(back_populates="profile")  # type: ignore
