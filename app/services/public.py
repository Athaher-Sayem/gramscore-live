"""Read-only data for the public pages. Nothing here needs an account."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.extensions import db
from app.models import Match, MatchEvent, Tournament
from app.services.badminton_scoring import state_payload as badminton_payload
from app.services.cricket_common import replay_innings
from app.services.cricket_scorecard import scorecard
from app.services.football_scoring import lineups_for_match
from app.services.scoring import football as football_engine
from flask_babel import gettext as _
from flask_babel import lazy_gettext as _l
from flask_babel import ngettext
from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload, selectinload

LIVE_STATUSES = ("live", "paused", "interval")
UPCOMING_STATUSES = ("scheduled", "ready")

STATUS_LABELS = {
    "scheduled": _l("Upcoming"),
    "ready": _l("Upcoming"),
    "live": _l("Live"),
    "paused": _l("Paused"),
    "interval": _l("Break"),
    "completed": _l("Finished"),
    "postponed": _l("Postponed"),
    "cancelled": _l("Cancelled"),
    "abandoned": _l("Abandoned"),
    "forfeited": _l("Forfeited"),
}

TOURNAMENT_STATUS_LABELS = {
    "registration_open": _l("Registration open"),
    "registration_closed": _l("Registration closed"),
    "upcoming": _l("Upcoming"),
    "ongoing": _l("Ongoing"),
    "completed": _l("Finished"),
    "cancelled": _l("Cancelled"),
}

FORMAT_LABELS = {
    "knockout": _l("Knockout"),
    "round_robin": _l("Round robin"),
    "league": _l("League"),
    "group_knockout": _l("Groups and knockout"),
}

FOOTBALL_EVENT_LABELS = {
    "goal": _l("Goal"),
    "own_goal": _l("Own goal"),
    "penalty_goal": _l("Penalty goal"),
    "missed_penalty": _l("Missed penalty"),
    "shootout_goal": _l("Shootout goal"),
    "shootout_miss": _l("Shootout miss"),
    "yellow_card": _l("Yellow card"),
    "red_card": _l("Red card"),
    "substitution": _l("Substitution"),
}


def _visible_matches():
    return (
        select(Match)
        .outerjoin(Match.tournament)
        .where(or_(Match.tournament_id.is_(None), Tournament.status != "draft"))
        .options(
            selectinload(Match.sides),
            selectinload(Match.cricket_innings),
            joinedload(Match.tournament),
            joinedload(Match.sport),
            joinedload(Match.venue),
        )
    )


def live_matches(limit: int = 30) -> list[Match]:
    return list(
        db.session.scalars(
            _visible_matches()
            .where(Match.status.in_(LIVE_STATUSES))
            .order_by(Match.started_at.desc().nulls_last(), Match.id)
            .limit(limit)
        )
    )


def upcoming_matches(limit: int = 6) -> list[Match]:
    # A match that is a few hours late is still upcoming; an old forgotten one is not.
    since = datetime.now(UTC) - timedelta(hours=12)
    return list(
        db.session.scalars(
            _visible_matches()
            .where(Match.status.in_(UPCOMING_STATUSES), Match.scheduled_at >= since)
            .order_by(Match.scheduled_at, Match.id)
            .limit(limit)
        )
    )


def recent_results(limit: int = 6) -> list[Match]:
    return list(
        db.session.scalars(
            _visible_matches()
            .where(Match.status == "completed")
            .order_by(Match.ended_at.desc().nulls_last(), Match.id.desc())
            .limit(limit)
        )
    )


def public_match(slug: str) -> Match | None:
    return db.session.scalar(_visible_matches().where(Match.slug == slug))


def public_tournaments() -> list[Tournament]:
    return list(
        db.session.scalars(
            select(Tournament)
            .where(Tournament.status != "draft")
            .options(joinedload(Tournament.sport), joinedload(Tournament.location))
            .order_by(Tournament.start_date.desc(), Tournament.id.desc())
            .limit(100)
        )
    )


def public_tournament(slug: str) -> Tournament | None:
    return db.session.scalar(
        select(Tournament).where(Tournament.slug == slug, Tournament.status != "draft")
    )


def tournament_matches(tournament: Tournament) -> list[Match]:
    return list(
        db.session.scalars(
            _visible_matches()
            .where(Match.tournament_id == tournament.id)
            .order_by(Match.scheduled_at, Match.id)
        )
    )


def side_score(match: Match, label: str) -> dict:
    """The main number for one side, with an optional smaller detail."""
    if match.status in UPCOMING_STATUSES:
        return {"main": "", "detail": ""}
    value = (match.score_summary or {}).get(label.lower())
    if value is None:
        return {"main": "–", "detail": ""}
    if not isinstance(value, dict):
        return {"main": str(value), "detail": ""}
    if "runs" in value:
        return {
            "main": f"{value['runs']}/{value.get('wickets', 0)}",
            "detail": _("%(overs)s ov", overs=value.get("overs", "0.0")),
        }
    if "games" in value:
        detail = "" if match.status == "completed" else str(value.get("points", 0))
        return {"main": str(value["games"]), "detail": detail}
    return {"main": str(value.get("goals", "–")), "detail": ""}


def result_text(match: Match) -> str | None:
    """The result in the reader's language, built from the stored winner."""
    if match.status not in {"completed", "forfeited"}:
        return None
    winner = match.side(match.winner_side) if match.winner_side else None
    if winner is None:
        return _("Match drawn") if match.status == "completed" else None
    team = winner.display_name_snapshot
    second = next((item for item in match.cricket_innings if item.innings_number == 2), None)
    if match.sport.code == "cricket" and second is not None and match.status == "completed":
        if second.batting_side == match.winner_side:
            left = second.max_wickets - second.wickets
            return ngettext(
                "%(team)s won by %(num)d wicket", "%(team)s won by %(num)d wickets", left, team=team
            )
        runs = (second.target or 1) - 1 - second.runs
        return ngettext(
            "%(team)s won by %(num)d run", "%(team)s won by %(num)d runs", runs, team=team
        )
    return _("%(team)s won", team=team)


def poll_seconds(match: Match) -> int:
    """How often an open page asks for news. Zero means the match is over."""
    if match.status in LIVE_STATUSES:
        return 5
    if match.status in UPCOMING_STATUSES or match.status == "postponed":
        return 30
    return 0


def _football(match: Match) -> dict:
    state = match.football_state
    if state is None or state.status in UPCOMING_STATUSES:
        return {"clock": None, "events": [], "lineups": _football_lineups(match)}
    events = db.session.scalars(
        select(MatchEvent)
        .where(
            MatchEvent.match_id == match.id,
            MatchEvent.voided_at.is_(None),
            MatchEvent.event_type.in_(FOOTBALL_EVENT_LABELS),
        )
        .order_by(MatchEvent.seq.desc())
    ).all()
    clock = football_engine.clock_payload(
        {
            "period": state.period,
            "clock_started_at": state.clock_started_at,
            "accumulated_seconds": state.accumulated_seconds,
            "period_base_seconds": state.period_base_seconds,
            "is_clock_running": state.is_clock_running,
            "stoppage_seconds": state.stoppage_seconds,
        },
        datetime.now(UTC),
    )
    return {
        "clock": clock,
        "period_label": _period_label(clock["period"]),
        "shootout": (state.shootout_a, state.shootout_b),
        "events": [
            {
                "type": event.event_type,
                "label": FOOTBALL_EVENT_LABELS[event.event_type],
                "side": event.payload.get("side"),
                "minute": event.payload.get("minute"),
                "player": event.payload.get("player_name"),
                "related": event.payload.get("related_player_name"),
            }
            for event in events
        ],
        "lineups": _football_lineups(match),
    }


def _period_label(period: int) -> str:
    return {
        1: _("First half"),
        2: _("Second half"),
        3: _("Extra time"),
        4: _("Extra time"),
        5: _("Shootout"),
    }.get(period, "")


def _football_lineups(match: Match) -> dict:
    result = {"A": [], "B": []}
    for row in lineups_for_match(match):
        result[row.side].append(row)
    return result


def _cricket(match: Match) -> dict:
    innings = [
        scorecard(match, item, replay_innings(item))
        for item in match.cricket_innings
        if item.status not in {"setup", "pending_setup"}
    ]
    state = match.cricket_state
    return {
        "innings": list(reversed(innings)),
        "current": innings[-1] if innings and match.status in LIVE_STATUSES else None,
        "toss_side": match.side(state.toss_winner_side) if state else None,
        "toss_decision": state.toss_decision if state else None,
        "break_target": state.target if state and match.status == "interval" else None,
    }


def match_detail(match: Match) -> dict:
    if match.sport.code == "football":
        return _football(match)
    if match.sport.code == "cricket":
        return _cricket(match)
    return badminton_payload(match) if match.badminton_state is not None else {}
