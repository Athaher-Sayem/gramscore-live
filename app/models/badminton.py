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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import utcnow

if TYPE_CHECKING:
    from app.models.match import Match
    from app.models.player import Player


class BadmintonMatchState(db.Model):
    __tablename__ = "badminton_match_state"

    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), primary_key=True
    )
    current_game_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    games_a: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    games_b: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    serving_side: Mapped[str | None] = mapped_column(String(1))
    server_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    receiver_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    first_server_side: Mapped[str | None] = mapped_column(String(1))
    first_server_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    first_receiver_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    interval_state: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    change_ends_state: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    game_break: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="setup", nullable=False)
    last_event_seq: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    match: Mapped[Match] = relationship(back_populates="badminton_state")
    server: Mapped[Player | None] = relationship(foreign_keys=[server_player_id])
    receiver: Mapped[Player | None] = relationship(foreign_keys=[receiver_player_id])


class BadmintonGame(db.Model):
    __tablename__ = "badminton_game"
    __table_args__ = (
        UniqueConstraint("match_id", "game_number", name="uq_badminton_game_match_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    game_number: Mapped[int] = mapped_column(Integer, nullable=False)
    points_a: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    points_b: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    winner_side: Mapped[str | None] = mapped_column(String(1))
    status: Mapped[str] = mapped_column(String(24), default="in_progress", nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    match: Mapped[Match] = relationship(back_populates="badminton_games")
    rallies: Mapped[list[BadmintonRally]] = relationship(
        back_populates="game", cascade="all, delete-orphan", order_by="BadmintonRally.id"
    )


class BadmintonRally(db.Model):
    __tablename__ = "badminton_rally"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    game_id: Mapped[int] = mapped_column(
        ForeignKey("badminton_game.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[int] = mapped_column(
        ForeignKey("match_event.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    rally_number: Mapped[int] = mapped_column(Integer, nullable=False)
    scoring_side: Mapped[str] = mapped_column(String(1), nullable=False)
    server_side: Mapped[str] = mapped_column(String(1), nullable=False)
    server_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    receiver_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    points_a_after: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    points_b_after: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_void: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    game: Mapped[BadmintonGame] = relationship(back_populates="rallies")
    server: Mapped[Player | None] = relationship(foreign_keys=[server_player_id])
    receiver: Mapped[Player | None] = relationship(foreign_keys=[receiver_player_id])
