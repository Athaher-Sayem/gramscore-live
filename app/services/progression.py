"""Move teams into later rounds when the matches that decide them finish.

Fixtures for later rounds start with labels such as "Winner of semi-final 1" or
"Group A winner". The label is kept on the side, so an undone result can put it back.
"""

from __future__ import annotations

from app.extensions import db
from app.models import FootballLineup, Match, MatchSide, TournamentEntry
from app.services.standings import compute_standings
from sqlalchemy import delete, select

FINISHED = {"completed", "cancelled", "abandoned", "forfeited"}
NOT_STARTED = {"scheduled", "ready"}


def _set_side(side: MatchSide, entry: TournamentEntry | None) -> None:
    """Put an entry on a side, or restore its label. Started matches are left alone."""
    target = side.match
    if target.status not in NOT_STARTED:
        return
    if side.entry_id == (entry.id if entry else None):
        return
    detail = dict(side.score_detail or {})
    if entry is not None:
        detail.setdefault("source_label", side.display_name_snapshot)
        side.entry_id = entry.id
        side.display_name_snapshot = entry.display_name
    else:
        side.entry_id = None
        side.display_name_snapshot = detail.get("source_label", "TBD")
    side.score_detail = detail
    # A lineup chosen for the previous team no longer applies.
    db.session.execute(
        delete(FootballLineup).where(
            FootballLineup.match_id == target.id, FootballLineup.side == side.side
        )
    )
    target.version += 1


def _advance_winner(match: Match) -> None:
    winner = match.side(match.winner_side) if match.winner_side else None
    entry = winner.entry if winner and match.status in {"completed", "forfeited"} else None
    sides = db.session.scalars(select(MatchSide).where(MatchSide.source_match_id == match.id))
    for side in sides.all():
        _set_side(side, entry)


def _advance_group(match: Match) -> None:
    group = match.group_name
    matches = db.session.scalars(
        select(Match).where(Match.tournament_id == match.tournament_id)
    ).all()
    group_matches = [item for item in matches if item.group_name == group]
    finished = all(item.status in FINISHED for item in group_matches)
    played = any(item.status == "completed" for item in group_matches)
    rows = (
        [row for row in compute_standings(match.tournament) if row["group"] == group]
        if finished and played
        else []
    )
    for position, label in enumerate((f"{group} winner", f"{group} runner-up")):
        entry = rows[position]["entry"] if position < len(rows) else None
        for item in matches:
            if item.group_name:
                continue
            for side in item.sides:
                original = (side.score_detail or {}).get("source_label", side.display_name_snapshot)
                if side.source_match_id is None and original == label:
                    _set_side(side, entry)


def update_later_rounds(match: Match) -> None:
    """Call after a result is recorded, corrected or undone, before the commit."""
    if match.tournament_id is None:
        return
    db.session.flush()
    _advance_winner(match)
    if match.group_name:
        _advance_group(match)
    db.session.flush()
