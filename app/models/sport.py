from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.venue import Venue

PARTICIPANT_TYPES = ("team", "individual", "pair")


class Sport(TimestampMixin, db.Model):
    __tablename__ = "sport"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(80))
    icon: Mapped[str | None] = mapped_column(String(32))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    categories: Mapped[list[SportCategory]] = relationship(
        back_populates="sport",
        order_by="SportCategory.sort_order",
        cascade="all, delete-orphan",
    )
    venues: Mapped[list[Venue]] = relationship(secondary="venue_sport", back_populates="sports")

    def __repr__(self) -> str:
        return f"<Sport {self.code}>"


class SportCategory(TimestampMixin, db.Model):
    __tablename__ = "sport_category"
    __table_args__ = (UniqueConstraint("sport_id", "name", name="uq_sport_category_sport_id_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sport_id: Mapped[int] = mapped_column(
        ForeignKey("sport.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(120))
    participant_type: Mapped[str] = mapped_column(String(16), nullable=False)
    default_players_per_side: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    sport: Mapped[Sport] = relationship(back_populates="categories")

    def __repr__(self) -> str:
        return f"<SportCategory {self.name}>"
