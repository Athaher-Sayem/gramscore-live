from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import JSONType, TimestampMixin

if TYPE_CHECKING:
    from app.models.location import Location
    from app.models.sport import Sport

VENUE_TYPES = ("field", "ground", "court", "hall", "other")


class Venue(TimestampMixin, db.Model):
    __tablename__ = "venue"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    venue_type: Mapped[str] = mapped_column(String(32), nullable=False)
    location_id: Mapped[int] = mapped_column(
        ForeignKey("location.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    address: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(String(1000))
    photo_path: Mapped[str | None] = mapped_column(String(255))
    facilities: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    location: Mapped[Location] = relationship()
    sports: Mapped[list[Sport]] = relationship(
        secondary="venue_sport", back_populates="venues", lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<Venue {self.slug}>"


class VenueSport(db.Model):
    __tablename__ = "venue_sport"
    __table_args__ = (
        UniqueConstraint("venue_id", "sport_id", name="uq_venue_sport_venue_id_sport_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venue.id", ondelete="CASCADE"), nullable=False
    )
    sport_id: Mapped[int] = mapped_column(
        ForeignKey("sport.id", ondelete="CASCADE"), nullable=False, index=True
    )
