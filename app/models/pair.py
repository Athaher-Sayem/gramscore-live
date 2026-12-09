from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.player import Player

PAIR_STATUSES = ("active", "inactive", "withdrawn")


class Pair(TimestampMixin, db.Model):
    __tablename__ = "pair"
    __table_args__ = (
        CheckConstraint("player_a_id <> player_b_id", name="ck_pair_players_different"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    player_a_id: Mapped[int] = mapped_column(
        ForeignKey("player.id", ondelete="CASCADE"), nullable=False, index=True
    )
    player_b_id: Mapped[int] = mapped_column(
        ForeignKey("player.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    player_a: Mapped[Player] = relationship(foreign_keys=[player_a_id], lazy="joined")
    player_b: Mapped[Player] = relationship(foreign_keys=[player_b_id], lazy="joined")

    def __repr__(self) -> str:
        return f"<Pair {self.name}>"
