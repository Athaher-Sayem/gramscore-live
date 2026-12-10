from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import JSONType, TimestampMixin

if TYPE_CHECKING:
    from app.models.badminton import BadmintonGame, BadmintonMatchState
    from app.models.cricket import (
        CricketInnings,
        CricketLineup,
        CricketMatchState,
    )
    from app.models.football import FootballEvent, FootballLineup, FootballMatchState
    from app.models.match_event import MatchEvent
    from app.models.sport import Sport, SportCategory
    from app.models.tournament import Tournament, TournamentEntry
    from app.models.user import User
    from app.models.venue import Venue

MATCH_STATUSES = (
    "scheduled",
    "ready",
    "live",
    "paused",
    "interval",
    "completed",
    "postponed",
    "cancelled",
    "abandoned",
    "forfeited",
)

OFFICIAL_ROLES = ("referee", "umpire", "scorer", "assistant")


class Match(TimestampMixin, db.Model):
    __tablename__ = "match"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(220), unique=True, nullable=False, index=True)
    tournament_id: Mapped[int | None] = mapped_column(
        ForeignKey("tournament.id", ondelete="SET NULL"), index=True
    )
    sport_id: Mapped[int] = mapped_column(
        ForeignKey("sport.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("sport_category.id", ondelete="SET NULL")
    )
    venue_id: Mapped[int | None] = mapped_column(
        ForeignKey("venue.id", ondelete="SET NULL"), index=True
    )
    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(24), default="scheduled", nullable=False, index=True)
    round_name: Mapped[str | None] = mapped_column(String(80))
    group_name: Mapped[str | None] = mapped_column(String(80))
    stage: Mapped[str | None] = mapped_column(String(80))
    bracket_position: Mapped[int | None] = mapped_column(Integer)
    ruleset_id: Mapped[int | None] = mapped_column(ForeignKey("ruleset.id", ondelete="SET NULL"))
    ruleset_snapshot: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    score_summary: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    result_summary: Mapped[str | None] = mapped_column(Text)
    winner_side: Mapped[str | None] = mapped_column(String(1))
    scorer_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    tournament: Mapped[Tournament | None] = relationship(back_populates="matches")
    sport: Mapped[Sport] = relationship()
    category: Mapped[SportCategory | None] = relationship()
    venue: Mapped[Venue | None] = relationship()
    scorer: Mapped[User | None] = relationship(foreign_keys=[scorer_id])
    created_by: Mapped[User | None] = relationship(foreign_keys=[created_by_id])
    sides: Mapped[list[MatchSide]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        order_by="MatchSide.side",
        foreign_keys="MatchSide.match_id",
    )
    officials: Mapped[list[MatchOfficial]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    events: Mapped[list[MatchEvent]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        order_by="MatchEvent.seq",
        foreign_keys="MatchEvent.match_id",
    )
    football_state: Mapped[FootballMatchState | None] = relationship(
        back_populates="match", cascade="all, delete-orphan", uselist=False
    )
    football_lineups: Mapped[list[FootballLineup]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    football_events: Mapped[list[FootballEvent]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    cricket_state: Mapped[CricketMatchState | None] = relationship(
        back_populates="match", cascade="all, delete-orphan", uselist=False
    )
    cricket_innings: Mapped[list[CricketInnings]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        order_by="CricketInnings.innings_number",
    )
    cricket_lineups: Mapped[list[CricketLineup]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    badminton_state: Mapped[BadmintonMatchState | None] = relationship(
        back_populates="match", cascade="all, delete-orphan", uselist=False
    )
    badminton_games: Mapped[list[BadmintonGame]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        order_by="BadmintonGame.game_number",
    )

    def side(self, label: str) -> MatchSide | None:
        return next((side for side in self.sides if side.side == label), None)

    def __repr__(self) -> str:
        return f"<Match {self.slug}>"


class MatchSide(db.Model):
    __tablename__ = "match_side"
    __table_args__ = (
        UniqueConstraint("match_id", "side", name="uq_match_side_match_id_side"),
        UniqueConstraint("match_id", "entry_id", name="uq_match_side_match_id_entry_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    side: Mapped[str] = mapped_column(String(1), nullable=False)
    entry_id: Mapped[int | None] = mapped_column(
        ForeignKey("tournament_entry.id", ondelete="SET NULL")
    )
    source_match_id: Mapped[int | None] = mapped_column(ForeignKey("match.id", ondelete="SET NULL"))
    source_side: Mapped[str | None] = mapped_column(String(1))
    display_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    score: Mapped[int | None] = mapped_column(Integer)
    score_detail: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    is_home: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    match: Mapped[Match] = relationship(back_populates="sides", foreign_keys=[match_id])
    entry: Mapped[TournamentEntry | None] = relationship()
    source_match: Mapped[Match | None] = relationship(foreign_keys=[source_match_id])

    def __repr__(self) -> str:
        return f"<MatchSide {self.side} {self.display_name_snapshot}>"


class MatchOfficial(db.Model):
    __tablename__ = "match_official"
    __table_args__ = (
        UniqueConstraint("match_id", "user_id", "role", name="uq_match_official_match_user_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)

    match: Mapped[Match] = relationship(back_populates="officials")
    user: Mapped[User] = relationship(lazy="joined")

    def __repr__(self) -> str:
        return f"<MatchOfficial {self.role} user={self.user_id}>"
