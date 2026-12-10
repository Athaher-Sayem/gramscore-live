from __future__ import annotations

from app.extensions import db
from app.models import TournamentStaff
from sqlalchemy import select


def can_score_match(user, match) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superadmin or user.is_admin:
        return True
    if match.scorer_id == user.id:
        return True
    if match.tournament_id:
        staff = db.session.scalar(
            select(TournamentStaff.id).where(
                TournamentStaff.tournament_id == match.tournament_id,
                TournamentStaff.user_id == user.id,
                TournamentStaff.role == "scorer",
            )
        )
        if staff is not None:
            return True
    return False
