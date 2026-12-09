from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import JSONType, utcnow

if TYPE_CHECKING:
    from app.models.match import Match
    from app.models.user import User


class MatchEvent(db.Model):
    __tablename__ = "match_event"
    __table_args__ = (
        UniqueConstraint("match_id", "client_uuid", name="uq_match_event_match_id_client_uuid"),
        UniqueConstraint("match_id", "seq", name="uq_match_event_match_id_seq"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    client_uuid: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    actor_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="RESTRICT"), nullable=False
    )
    match_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    correction_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("match_event.id", ondelete="SET NULL")
    )
    reason: Mapped[str | None] = mapped_column(Text)

    match: Mapped[Match] = relationship(back_populates="events")
    actor: Mapped[User] = relationship(foreign_keys=[actor_id], lazy="joined")
    voided_by: Mapped[User | None] = relationship(foreign_keys=[voided_by_id])
    correction_of: Mapped[MatchEvent | None] = relationship(
        remote_side=[id], foreign_keys=[correction_of_id]
    )

    def __repr__(self) -> str:
        return f"<MatchEvent {self.match_id}:{self.seq} {self.event_type}>"
