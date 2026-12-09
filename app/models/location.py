from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

LOCATION_TYPES = (
    "division",
    "district",
    "upazila",
    "union",
    "ward",
    "village",
    "locality",
)

PARENT_TYPE_MAP = {
    "division": None,
    "district": "division",
    "upazila": "district",
    "union": "upazila",
    "ward": "upazila",
    "village": "union",
    "locality": "union",
}


class Location(TimestampMixin, db.Model):
    __tablename__ = "location"
    __table_args__ = (Index("ix_location_parent_type", "parent_id", "location_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("location.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    name_bn: Mapped[str | None] = mapped_column(String(160))
    location_type: Mapped[str] = mapped_column(String(32), nullable=False)
    code: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    parent: Mapped[Location | None] = relationship(remote_side=[id], back_populates="children")
    children: Mapped[list[Location]] = relationship(back_populates="parent")

    @property
    def full_name(self) -> str:
        names = []
        node: Location | None = self
        while node is not None:
            names.append(node.name)
            node = node.parent
        return " → ".join(reversed(names))

    def __repr__(self) -> str:
        return f"<Location {self.location_type}:{self.name}>"
