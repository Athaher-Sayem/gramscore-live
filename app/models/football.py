from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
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
from app.models.base import TimestampMixin, utcnow

if TYPE_CHECKING:
    from app.models.match import Match
    from app.models.match_event import MatchEvent
    from app.models.player import Player


class FootballMatchState(db.Model):
    __tablename__ = "football_match_state"

    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), primary_key=True
    )
    period: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    period_length_seconds: Mapped[int] = mapped_column(Integer, default=45 * 60, nullable=False)
    period_base_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accumulated_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    clock_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_clock_running: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    stoppage_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_a: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_b: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    shootout_a: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    shootout_b: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="scheduled", nullable=False)
    last_event_seq: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    match: Mapped[Match] = relationship(back_populates="football_state")


class FootballLineup(TimestampMixin, db.Model):
    __tablename__ = "football_lineup"
    __table_args__ = (
        UniqueConstraint("match_id", "player_id", name="uq_football_lineup_match_player"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    side: Mapped[str] = mapped_column(String(1), nullable=False)
    player_id: Mapped[int] = mapped_column(
        ForeignKey("player.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_starter: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_captain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_goalkeeper: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    jersey_number: Mapped[int | None] = mapped_column(Integer)
    position: Mapped[str | None] = mapped_column(String(80))

    match: Mapped[Match] = relationship(back_populates="football_lineups")
    player: Mapped[Player] = relationship(lazy="joined")


class FootballEvent(db.Model):
    __tablename__ = "football_event"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[int] = mapped_column(
        ForeignKey("match_event.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    side: Mapped[str] = mapped_column(String(1), nullable=False)
    player_id: Mapped[int | None] = mapped_column(ForeignKey("player.id", ondelete="SET NULL"))
    related_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    minute: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    period: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    added_time: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    is_void: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    match: Mapped[Match] = relationship(back_populates="football_events")
    event: Mapped[MatchEvent] = relationship()
    player: Mapped[Player | None] = relationship(foreign_keys=[player_id], lazy="joined")
    related_player: Mapped[Player | None] = relationship(
        foreign_keys=[related_player_id], lazy="joined"
    )
