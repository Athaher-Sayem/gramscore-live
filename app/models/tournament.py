from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import JSONType, TimestampMixin

if TYPE_CHECKING:
    from app.models.location import Location
    from app.models.match import Match
    from app.models.organization import Organization
    from app.models.pair import Pair
    from app.models.player import Player
    from app.models.ruleset import Ruleset
    from app.models.sport import Sport, SportCategory
    from app.models.team import Team
    from app.models.user import User
    from app.models.venue import Venue

TOURNAMENT_STATUSES = (
    "draft",
    "registration_open",
    "registration_closed",
    "upcoming",
    "ongoing",
    "completed",
    "cancelled",
)

TOURNAMENT_FORMATS = ("knockout", "round_robin", "league", "group_knockout")

ENTRY_STATUSES = ("pending", "approved", "rejected", "withdrawn", "eliminated")

STAFF_ROLES = ("organizer", "manager", "scorer", "referee")


class Tournament(TimestampMixin, db.Model):
    __tablename__ = "tournament"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    sport_id: Mapped[int] = mapped_column(
        ForeignKey("sport.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category_id: Mapped[int] = mapped_column(
        ForeignKey("sport_category.id", ondelete="RESTRICT"), nullable=False
    )
    organization_id: Mapped[int | None] = mapped_column(
        ForeignKey("organization.id", ondelete="SET NULL")
    )
    organizer_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[int] = mapped_column(
        ForeignKey("location.id", ondelete="RESTRICT"), nullable=False
    )
    venue_id: Mapped[int | None] = mapped_column(ForeignKey("venue.id", ondelete="SET NULL"))
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    registration_deadline: Mapped[date | None] = mapped_column(Date)
    registration_fee: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    prize_info: Mapped[str | None] = mapped_column(Text)
    image_path: Mapped[str | None] = mapped_column(String(255))
    ruleset_id: Mapped[int] = mapped_column(
        ForeignKey("ruleset.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False, index=True)
    format: Mapped[str] = mapped_column(String(32), default="round_robin", nullable=False)
    max_entries: Mapped[int | None] = mapped_column(Integer)
    tiebreak_config: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)

    sport: Mapped[Sport] = relationship()
    category: Mapped[SportCategory] = relationship()
    organization: Mapped[Organization | None] = relationship()
    organizer: Mapped[User] = relationship(foreign_keys=[organizer_id])
    location: Mapped[Location] = relationship()
    venue: Mapped[Venue | None] = relationship()
    ruleset: Mapped[Ruleset] = relationship()

    staff: Mapped[list[TournamentStaff]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan"
    )
    entries: Mapped[list[TournamentEntry]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan"
    )
    matches: Mapped[list[Match]] = relationship(back_populates="tournament")

    @property
    def approved_entries(self) -> list[TournamentEntry]:
        return [entry for entry in self.entries if entry.status == "approved"]

    def __repr__(self) -> str:
        return f"<Tournament {self.slug}>"


class TournamentStaff(db.Model):
    __tablename__ = "tournament_staff"
    __table_args__ = (
        UniqueConstraint(
            "tournament_id", "user_id", "role", name="uq_tournament_staff_tournament_user_role"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(
        ForeignKey("tournament.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)

    tournament: Mapped[Tournament] = relationship(back_populates="staff")
    user: Mapped[User] = relationship(lazy="joined")

    def __repr__(self) -> str:
        return f"<TournamentStaff {self.role} user={self.user_id}>"


class TournamentEntry(TimestampMixin, db.Model):
    __tablename__ = "tournament_entry"
    __table_args__ = (
        CheckConstraint(
            "("
            "entry_type = 'team' AND team_id IS NOT NULL AND "
            "player_id IS NULL AND pair_id IS NULL"
            ") OR ("
            "entry_type = 'player' AND player_id IS NOT NULL AND "
            "team_id IS NULL AND pair_id IS NULL"
            ") OR ("
            "entry_type = 'pair' AND pair_id IS NOT NULL AND "
            "team_id IS NULL AND player_id IS NULL"
            ")",
            name="ck_tournament_entry_participant",
        ),
        UniqueConstraint("tournament_id", "team_id", name="uq_tournament_entry_tournament_team"),
        UniqueConstraint(
            "tournament_id", "player_id", name="uq_tournament_entry_tournament_player"
        ),
        UniqueConstraint("tournament_id", "pair_id", name="uq_tournament_entry_tournament_pair"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(
        ForeignKey("tournament.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entry_type: Mapped[str] = mapped_column(String(16), nullable=False)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("team.id", ondelete="CASCADE"))
    player_id: Mapped[int | None] = mapped_column(ForeignKey("player.id", ondelete="CASCADE"))
    pair_id: Mapped[int | None] = mapped_column(ForeignKey("pair.id", ondelete="CASCADE"))
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    seed: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    registered_by_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)

    tournament: Mapped[Tournament] = relationship(back_populates="entries")
    team: Mapped[Team | None] = relationship()
    player: Mapped[Player | None] = relationship()
    pair: Mapped[Pair | None] = relationship()

    def __repr__(self) -> str:
        return f"<TournamentEntry {self.display_name}>"
