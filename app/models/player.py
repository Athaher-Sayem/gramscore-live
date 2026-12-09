from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.location import Location
    from app.models.sport import Sport
    from app.models.team import TeamMembership

AGE_CATEGORIES = ("U12", "U14", "U16", "U18", "Open", "Veterans", "Other")
GENDERS = ("male", "female", "other", "prefer_not_to_say")


class Player(TimestampMixin, db.Model):
    __tablename__ = "player"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    nickname: Mapped[str | None] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    photo_path: Mapped[str | None] = mapped_column(String(255))
    primary_location_id: Mapped[int | None] = mapped_column(
        ForeignKey("location.id", ondelete="SET NULL")
    )
    primary_sport_id: Mapped[int | None] = mapped_column(
        ForeignKey("sport.id", ondelete="SET NULL")
    )
    position: Mapped[str | None] = mapped_column(String(80))
    gender: Mapped[str | None] = mapped_column(String(24))
    age_category: Mapped[str | None] = mapped_column(String(32))
    biography: Mapped[str | None] = mapped_column(String(2000))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    contact_email: Mapped[str | None] = mapped_column(String(255))
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    primary_location: Mapped[Location | None] = relationship()
    primary_sport: Mapped[Sport | None] = relationship()
    memberships: Mapped[list[TeamMembership]] = relationship(back_populates="player")

    def __repr__(self) -> str:
        return f"<Player {self.slug}>"
