from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, ForeignKey, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.location import Location
    from app.models.organization import Organization
    from app.models.player import Player
    from app.models.sport import Sport
    from app.models.user import User


class Team(TimestampMixin, db.Model):
    __tablename__ = "team"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport_id: Mapped[int] = mapped_column(
        ForeignKey("sport.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    organization_id: Mapped[int | None] = mapped_column(
        ForeignKey("organization.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(40))
    slug: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    logo_path: Mapped[str | None] = mapped_column(String(255))
    color_primary: Mapped[str | None] = mapped_column(String(7))
    color_secondary: Mapped[str | None] = mapped_column(String(7))
    home_location_id: Mapped[int | None] = mapped_column(
        ForeignKey("location.id", ondelete="SET NULL")
    )
    founded_year: Mapped[int | None] = mapped_column(SmallInteger)
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    coach_name: Mapped[str | None] = mapped_column(String(160))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    contact_email: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(String(1000))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    sport: Mapped[Sport] = relationship()
    organization: Mapped[Organization | None] = relationship()
    home_location: Mapped[Location | None] = relationship()
    manager: Mapped[User | None] = relationship(foreign_keys=[manager_id])
    memberships: Mapped[list[TeamMembership]] = relationship(
        back_populates="team",
        cascade="all, delete-orphan",
        order_by="TeamMembership.jersey_number",
    )

    @property
    def active_memberships(self) -> list[TeamMembership]:
        return [membership for membership in self.memberships if membership.is_active]

    @property
    def captain(self) -> Player | None:
        for membership in self.memberships:
            if membership.is_active and membership.is_captain:
                return membership.player
        return None

    def __repr__(self) -> str:
        return f"<Team {self.slug}>"


class TeamMembership(TimestampMixin, db.Model):
    __tablename__ = "team_membership"
    __table_args__ = (
        UniqueConstraint("team_id", "player_id", name="uq_team_membership_team_id_player_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(
        ForeignKey("team.id", ondelete="CASCADE"), nullable=False, index=True
    )
    player_id: Mapped[int] = mapped_column(
        ForeignKey("player.id", ondelete="CASCADE"), nullable=False, index=True
    )
    jersey_number: Mapped[int | None] = mapped_column(SmallInteger)
    position: Mapped[str | None] = mapped_column(String(80))
    is_captain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_vice_captain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    joined_at: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    left_at: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    team: Mapped[Team] = relationship(back_populates="memberships")
    player: Mapped[Player] = relationship(back_populates="memberships", lazy="joined")

    def __repr__(self) -> str:
        return f"<TeamMembership team={self.team_id} player={self.player_id}>"
