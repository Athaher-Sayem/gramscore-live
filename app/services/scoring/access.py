from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.extensions import db
from app.models import Match, TournamentStaff
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import joinedload, selectinload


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


def is_public_match(match) -> bool:
    """Matches of a draft tournament stay hidden until the organizer opens it."""
    return match.tournament is None or match.tournament.status != "draft"


def can_view_match(user, match) -> bool:
    return is_public_match(match) or can_score_match(user, match)


def matches_to_score(user, limit: int = 100) -> list[Match]:
    """Open matches this person may score, and the last day's results for corrections."""
    since = datetime.now(UTC) - timedelta(days=1)
    query = select(Match).where(
        or_(
            Match.status.in_(("scheduled", "ready", "live", "paused", "interval")),
            and_(Match.status == "completed", Match.ended_at >= since),
        )
    )
    if not (user.is_superadmin or user.is_admin):
        staffed = select(TournamentStaff.tournament_id).where(
            TournamentStaff.user_id == user.id, TournamentStaff.role == "scorer"
        )
        query = query.where(or_(Match.scorer_id == user.id, Match.tournament_id.in_(staffed)))
    return list(
        db.session.scalars(
            query.options(
                selectinload(Match.sides),
                selectinload(Match.cricket_innings),
                joinedload(Match.sport),
                joinedload(Match.tournament),
            )
            .order_by(Match.scheduled_at, Match.id)
            .limit(limit)
        )
    )
