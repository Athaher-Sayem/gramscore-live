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


class CricketMatchState(db.Model):
    __tablename__ = "cricket_match_state"

    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), primary_key=True
    )
    current_innings_id: Mapped[int | None] = mapped_column(
        ForeignKey("cricket_innings.id", ondelete="SET NULL")
    )
    innings_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    target: Mapped[int | None] = mapped_column(Integer)
    toss_winner_side: Mapped[str | None] = mapped_column(String(1))
    toss_decision: Mapped[str | None] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(24), default="setup", nullable=False)
    last_event_seq: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    match: Mapped[Match] = relationship(back_populates="cricket_state")
    current_innings: Mapped[CricketInnings | None] = relationship(foreign_keys=[current_innings_id])


class CricketInnings(db.Model):
    __tablename__ = "cricket_innings"
    __table_args__ = (
        UniqueConstraint("match_id", "innings_number", name="uq_cricket_innings_match_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    innings_number: Mapped[int] = mapped_column(Integer, nullable=False)
    batting_side: Mapped[str] = mapped_column(String(1), nullable=False)
    bowling_side: Mapped[str] = mapped_column(String(1), nullable=False)
    opening_striker_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    opening_non_striker_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    opening_bowler_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    target: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(24), default="pending_setup", nullable=False)
    max_overs: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    max_wickets: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    balls_per_over: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wickets: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    legal_balls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wides: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    no_balls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    byes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    leg_byes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    penalty_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    match: Mapped[Match] = relationship(back_populates="cricket_innings")
    deliveries: Mapped[list[CricketDelivery]] = relationship(
        back_populates="innings",
        cascade="all, delete-orphan",
        order_by="CricketDelivery.id",
    )
    wicket_rows: Mapped[list[CricketWicket]] = relationship(
        back_populates="innings", cascade="all, delete-orphan"
    )

    @property
    def overs_display(self) -> str:
        return f"{self.legal_balls // self.balls_per_over}.{self.legal_balls % self.balls_per_over}"


class CricketDelivery(db.Model):
    __tablename__ = "cricket_delivery"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    innings_id: Mapped[int] = mapped_column(
        ForeignKey("cricket_innings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[int] = mapped_column(
        ForeignKey("match_event.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    over_number: Mapped[int] = mapped_column(Integer, nullable=False)
    ball_in_over: Mapped[int] = mapped_column(Integer, nullable=False)
    batter_id: Mapped[int | None] = mapped_column(ForeignKey("player.id", ondelete="SET NULL"))
    non_striker_id: Mapped[int | None] = mapped_column(ForeignKey("player.id", ondelete="SET NULL"))
    bowler_id: Mapped[int | None] = mapped_column(ForeignKey("player.id", ondelete="SET NULL"))
    new_batter_id: Mapped[int | None] = mapped_column(ForeignKey("player.id", ondelete="SET NULL"))
    runs_batter: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extras_type: Mapped[str | None] = mapped_column(String(16))
    extras_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_legal_ball: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_wicket: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_void: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    innings: Mapped[CricketInnings] = relationship(back_populates="deliveries")
    batter: Mapped[Player | None] = relationship(foreign_keys=[batter_id], lazy="joined")
    non_striker: Mapped[Player | None] = relationship(foreign_keys=[non_striker_id], lazy="joined")
    bowler: Mapped[Player | None] = relationship(foreign_keys=[bowler_id], lazy="joined")
    new_batter: Mapped[Player | None] = relationship(foreign_keys=[new_batter_id])
    wicket: Mapped[CricketWicket | None] = relationship(
        back_populates="delivery",
        uselist=False,
        foreign_keys="CricketWicket.delivery_id",
    )


class CricketWicket(db.Model):
    __tablename__ = "cricket_wicket"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    innings_id: Mapped[int] = mapped_column(
        ForeignKey("cricket_innings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    delivery_id: Mapped[int | None] = mapped_column(
        ForeignKey("cricket_delivery.id", ondelete="CASCADE"), unique=True
    )
    dismissed_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL")
    )
    wicket_type: Mapped[str] = mapped_column(String(24), nullable=False)
    bowler_id: Mapped[int | None] = mapped_column(ForeignKey("player.id", ondelete="SET NULL"))
    fielder_id: Mapped[int | None] = mapped_column(ForeignKey("player.id", ondelete="SET NULL"))
    batter_runs_at_dismissal: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    team_runs_at_dismissal: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_void: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    innings: Mapped[CricketInnings] = relationship(back_populates="wicket_rows")
    delivery: Mapped[CricketDelivery | None] = relationship(
        back_populates="wicket", foreign_keys=[delivery_id]
    )
    dismissed_player: Mapped[Player | None] = relationship(
        foreign_keys=[dismissed_player_id], lazy="joined"
    )
    bowler: Mapped[Player | None] = relationship(foreign_keys=[bowler_id], lazy="joined")
    fielder: Mapped[Player | None] = relationship(foreign_keys=[fielder_id], lazy="joined")


class CricketLineup(db.Model):
    __tablename__ = "cricket_lineup"
    __table_args__ = (
        UniqueConstraint("match_id", "player_id", name="uq_cricket_lineup_match_player"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    side: Mapped[str] = mapped_column(String(1), nullable=False)
    player_id: Mapped[int] = mapped_column(
        ForeignKey("player.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batting_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_captain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_wicketkeeper: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    match: Mapped[Match] = relationship(back_populates="cricket_lineups")
    player: Mapped[Player] = relationship(lazy="joined")
