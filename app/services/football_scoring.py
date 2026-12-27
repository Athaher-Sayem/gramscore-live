from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.extensions import db
from app.models import (
    FootballEvent,
    FootballLineup,
    FootballMatchState,
    Match,
    MatchEvent,
    TeamMembership,
)
from app.services.progression import update_later_rounds
from app.services.scoring import football as engine
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

# An event can wait on an offline phone for one long match.
MAX_SECONDS_AGO = 4 * 60 * 60


class VersionConflict(Exception):
    def __init__(self, current_version: int):
        self.current_version = current_version
        super().__init__("The match has changed since this action was prepared.")


def get_or_create_state(match: Match) -> FootballMatchState:
    state = db.session.get(FootballMatchState, match.id)
    if state is not None:
        return state
    rules = match.ruleset_snapshot or {}
    period_seconds = int(rules.get("period_minutes", 45)) * 60
    status = match.status if match.status in {"scheduled", "ready"} else "scheduled"
    state = FootballMatchState(
        match_id=match.id,
        period_length_seconds=period_seconds,
        status=status,
    )
    db.session.add(state)
    db.session.flush()
    return state


def _state_dict(state: FootballMatchState) -> dict:
    return {
        "period": state.period,
        "period_length_seconds": state.period_length_seconds,
        "period_base_seconds": state.period_base_seconds,
        "accumulated_seconds": state.accumulated_seconds,
        "clock_started_at": state.clock_started_at,
        "is_clock_running": state.is_clock_running,
        "stoppage_seconds": state.stoppage_seconds,
        "score_a": state.score_a,
        "score_b": state.score_b,
        "shootout_a": state.shootout_a,
        "shootout_b": state.shootout_b,
        "status": state.status,
    }


def _write_state(state: FootballMatchState, values: dict) -> None:
    state.period = values["period"]
    state.period_length_seconds = values["period_length_seconds"]
    state.period_base_seconds = values["period_base_seconds"]
    state.accumulated_seconds = values["accumulated_seconds"]
    state.clock_started_at = values["clock_started_at"]
    state.is_clock_running = values["is_clock_running"]
    state.stoppage_seconds = values["stoppage_seconds"]
    state.score_a = values["score_a"]
    state.score_b = values["score_b"]
    state.shootout_a = values["shootout_a"]
    state.shootout_b = values["shootout_b"]
    state.status = values["status"]


def _result_summary(match: Match, values: dict) -> str:
    return (
        f"{match.side('A').display_name_snapshot} "
        f"{values['score_a']}-{values['score_b']} "
        f"{match.side('B').display_name_snapshot}"
    )


def _match_status(state_status: str) -> str:
    if state_status == "live":
        return "live"
    if state_status == "paused":
        return "paused"
    if state_status == "interval":
        return "interval"
    if state_status == "completed":
        return "completed"
    return "scheduled"


def lineups_for_match(match: Match) -> list[FootballLineup]:
    return _lineups(match)


def _lineups(match: Match) -> list[FootballLineup]:
    return list(
        db.session.scalars(
            select(FootballLineup)
            .where(FootballLineup.match_id == match.id)
            .options(joinedload(FootballLineup.player))
            .order_by(
                FootballLineup.side,
                FootballLineup.is_starter.desc(),
                FootballLineup.jersey_number,
            )
        ).all()
    )


def _recent_events(match: Match) -> list[MatchEvent]:
    events = db.session.scalars(
        select(MatchEvent)
        .where(MatchEvent.match_id == match.id)
        .order_by(MatchEvent.seq.desc())
        .limit(50)
    ).all()
    return list(reversed(events))


def state_payload(match: Match, *, include_lineups: bool = True) -> dict:
    state = get_or_create_state(match)
    now = datetime.now(UTC)
    sides = {side.side: side for side in match.sides}
    events = _recent_events(match)
    payload = {
        "match": {
            "id": match.id,
            "slug": match.slug,
            "status": match.status,
            "version": match.version,
            "tournament": match.tournament.name if match.tournament else None,
            "round": match.round_name,
        },
        "sides": {
            label: {
                "display_name": sides[label].display_name_snapshot if label in sides else "TBD",
                "entry_id": sides[label].entry_id if label in sides else None,
            }
            for label in ("A", "B")
        },
        "score": {"a": state.score_a, "b": state.score_b},
        "shootout": {"a": state.shootout_a, "b": state.shootout_b},
        "clock": engine.clock_payload(_state_dict(state), now),
        "status": state.status,
        "stats": match_player_stats(match),
        "server_time": now.isoformat(),
        "events": [
            {
                "id": event.id,
                "seq": event.seq,
                "event_type": event.event_type,
                "payload": event.payload,
                "created_at": event.created_at.isoformat(),
                "voided": event.voided_at is not None,
            }
            for event in events
        ],
    }
    if include_lineups:
        payload["lineups"] = [
            {
                "id": lineup.id,
                "side": lineup.side,
                "player_id": lineup.player_id,
                "player_name": lineup.player.display_name,
                "is_starter": lineup.is_starter,
                "is_captain": lineup.is_captain,
                "is_goalkeeper": lineup.is_goalkeeper,
                "jersey_number": lineup.jersey_number,
            }
            for lineup in _lineups(match)
        ]
    payload["etag"] = f'W/"match-{match.id}-v{match.version}"'
    return payload


def _side_team(match: Match, side: str):
    match_side = match.side(side)
    if match_side is None or match_side.entry is None:
        raise ValueError("The match side is not ready.")
    if match_side.entry.team_id is None:
        raise ValueError("Football lineups require team entries.")
    return match_side.entry.team


def _team_roster(team_id: int):
    return list(
        db.session.scalars(
            select(TeamMembership)
            .where(
                TeamMembership.team_id == team_id,
                TeamMembership.is_active.is_(True),
            )
            .options(joinedload(TeamMembership.player))
            .order_by(TeamMembership.jersey_number, TeamMembership.player_id)
        ).all()
    )


def save_lineups(
    match: Match,
    *,
    side: str,
    starters: list[int],
    substitutes: list[int],
    captain_id: int | None,
    goalkeeper_id: int | None,
) -> None:
    if match.status not in {"scheduled", "ready"}:
        raise ValueError("Lineups can only be changed before kick-off.")
    if side not in {"A", "B"}:
        raise ValueError("Choose a valid side.")
    rules = match.ruleset_snapshot or {}
    required = int(rules.get("players_per_side", 11))
    max_subs = int(rules.get("max_substitutes", 7))
    if len(starters) != required:
        raise ValueError(f"Select exactly {required} starters.")
    if len(substitutes) > max_subs:
        raise ValueError(f"Select no more than {max_subs} substitutes.")
    if set(starters) & set(substitutes):
        raise ValueError("A player cannot be both a starter and a substitute.")
    if captain_id is not None and captain_id not in starters:
        raise ValueError("The captain must be a starter.")
    if goalkeeper_id is not None and goalkeeper_id not in starters:
        raise ValueError("The goalkeeper must be a starter.")

    team = _side_team(match, side)
    roster = {membership.player_id: membership for membership in _team_roster(team.id)}
    for player_id in [*starters, *substitutes]:
        if player_id not in roster:
            raise ValueError("Every selected player must be on the team roster.")

    existing = db.session.scalars(
        select(FootballLineup).where(
            FootballLineup.match_id == match.id, FootballLineup.side == side
        )
    ).all()
    for row in existing:
        db.session.delete(row)
    db.session.flush()

    for player_id in starters:
        membership = roster[player_id]
        db.session.add(
            FootballLineup(
                match_id=match.id,
                side=side,
                player_id=player_id,
                is_starter=True,
                is_captain=player_id == captain_id,
                is_goalkeeper=player_id == goalkeeper_id,
                jersey_number=membership.jersey_number,
                position=membership.position,
            )
        )
    for player_id in substitutes:
        membership = roster[player_id]
        db.session.add(
            FootballLineup(
                match_id=match.id,
                side=side,
                player_id=player_id,
                is_starter=False,
                is_captain=False,
                is_goalkeeper=False,
                jersey_number=membership.jersey_number,
                position=membership.position,
            )
        )
    db.session.flush()


def _validate_player(
    match: Match, side: str, player_id: int, *, allow_substitute: bool = True
) -> FootballLineup:
    lineup = db.session.scalar(
        select(FootballLineup).where(
            FootballLineup.match_id == match.id,
            FootballLineup.side == side,
            FootballLineup.player_id == player_id,
        )
    )
    if lineup is None:
        raise ValueError("Select a player from the confirmed lineup.")
    if not allow_substitute and not lineup.is_starter:
        raise ValueError("Select a starting player.")
    return lineup


def record_event(
    match_id: int,
    *,
    actor,
    event_type: str,
    payload: dict,
    client_uuid: str,
    expected_version: int,
    seconds_ago: int = 0,
) -> dict:
    """Save one event. ``seconds_ago`` is for events a phone kept while it was offline."""
    if not client_uuid:
        raise ValueError("A client UUID is required.")
    if event_type not in engine.FOOTBALL_EVENT_TYPES:
        raise ValueError("Unknown football event type.")
    match = db.session.execute(
        select(Match).where(Match.id == match_id).with_for_update()
    ).scalar_one_or_none()
    if match is None:
        raise ValueError("Match not found.")
    if match.sport.code != "football":
        raise ValueError("This match is not a football match.")
    if match.status in {"completed", "cancelled", "abandoned", "forfeited"}:
        raise ValueError("This match is no longer open for scoring.")

    existing = db.session.scalar(
        select(MatchEvent).where(
            MatchEvent.match_id == match.id,
            MatchEvent.client_uuid == client_uuid,
        )
    )
    if existing is not None:
        return state_payload(match)
    if expected_version != match.version:
        raise VersionConflict(match.version)

    state = get_or_create_state(match)
    state_values = _state_dict(state)
    now = datetime.now(UTC) - timedelta(seconds=min(max(seconds_ago, 0), MAX_SECONDS_AGO))
    if state.clock_started_at is not None:
        # Never before the clock was last started.
        now = max(now, state.clock_started_at)

    payload = dict(payload or {})
    player_name = None
    related_player_name = None
    if event_type in engine.SIDE_EVENT_TYPES:
        side = payload.get("side")
        if side not in {"A", "B"}:
            raise ValueError("Choose side A or side B.")
        player_id = payload.get("player_id")
        if event_type in engine.PLAYER_EVENT_TYPES:
            if not isinstance(player_id, int):
                raise ValueError("Select a player.")
            lineup = _validate_player(match, side, player_id)
            player_name = lineup.player.display_name
        if event_type == "substitution":
            related_id = payload.get("related_player_id")
            if not isinstance(related_id, int) or related_id == player_id:
                raise ValueError("Select the substitute coming on.")
            related = _validate_player(match, side, related_id)
            related_player_name = related.player.display_name
        if event_type in {"goal", "penalty_goal"} and payload.get("related_player_id"):
            related = _validate_player(match, side, int(payload["related_player_id"]))
            related_player_name = related.player.display_name

    try:
        new_values = engine.apply_event(state_values, event_type, payload, now)
    except ValueError as error:
        raise ValueError(str(error)) from error

    minute = engine.match_minute(state_values, now)
    period = state_values["period"]
    _write_state(state, new_values)

    seq = (
        int(
            db.session.scalar(
                select(func.max(MatchEvent.seq)).where(MatchEvent.match_id == match.id)
            )
            or 0
        )
        + 1
    )
    event = MatchEvent(
        match_id=match.id,
        seq=seq,
        client_uuid=client_uuid,
        event_type=event_type,
        payload={
            **payload,
            "minute": minute,
            "period": period,
            "player_name": player_name,
            "related_player_name": related_player_name,
        },
        actor_id=actor.id,
        match_version=match.version + 1,
    )
    db.session.add(event)
    db.session.flush()

    if event_type in engine.SCORING_EVENT_TYPES | engine.DISCIPLINE_EVENT_TYPES:
        db.session.add(
            FootballEvent(
                match_id=match.id,
                event_id=event.id,
                side=payload.get("side", "A"),
                player_id=payload.get("player_id"),
                related_player_id=payload.get("related_player_id"),
                event_type=event_type,
                minute=minute,
                period=period,
                notes=payload.get("notes"),
            )
        )

    state.last_event_seq = seq
    match.version += 1
    match.score_summary = {"a": new_values["score_a"], "b": new_values["score_b"]}
    match.status = _match_status(new_values["status"])
    if event_type == "match_start":
        match.started_at = now
    if event_type == "full_time":
        match.ended_at = now
        match.winner_side = engine.winner_side(new_values)
        match.result_summary = _result_summary(match, new_values)
    if match.status == "completed":
        update_later_rounds(match)
    db.session.commit()
    return state_payload(match)


def undo_event(
    match_id: int,
    *,
    actor,
    target_event_id: int,
    reason: str,
    client_uuid: str,
    expected_version: int,
) -> dict:
    if not client_uuid:
        raise ValueError("A client UUID is required.")
    match = db.session.execute(
        select(Match).where(Match.id == match_id).with_for_update()
    ).scalar_one_or_none()
    if match is None:
        raise ValueError("Match not found.")
    if match.sport.code != "football":
        raise ValueError("This match is not a football match.")

    existing = db.session.scalar(
        select(MatchEvent).where(
            MatchEvent.match_id == match.id,
            MatchEvent.client_uuid == client_uuid,
        )
    )
    if existing is not None:
        return state_payload(match)
    if expected_version != match.version:
        raise VersionConflict(match.version)

    target = db.session.get(MatchEvent, target_event_id)
    if target is None or target.match_id != match.id:
        raise ValueError("Event not found.")
    if target.voided_at is not None:
        return state_payload(match)
    if target.event_type in engine.CLOCK_EVENT_TYPES:
        raise ValueError("Clock events cannot be undone. Use a match correction.")
    if target.event_type == "undo":
        raise ValueError("An undo event cannot be undone.")

    state = get_or_create_state(match)
    now = datetime.now(UTC)
    target.voided_at = now
    target.voided_by_id = actor.id
    target.reason = (reason or "").strip() or "Scorer correction"

    football_event = db.session.scalar(
        select(FootballEvent).where(FootballEvent.event_id == target.id)
    )
    if football_event is not None:
        football_event.is_void = True
        if target.event_type in {"goal", "penalty_goal"}:
            if football_event.side == "A":
                state.score_a = max(0, state.score_a - 1)
            else:
                state.score_b = max(0, state.score_b - 1)
        elif target.event_type == "own_goal":
            if football_event.side == "A":
                state.score_b = max(0, state.score_b - 1)
            else:
                state.score_a = max(0, state.score_a - 1)
        elif target.event_type == "shootout_goal":
            if football_event.side == "A":
                state.shootout_a = max(0, state.shootout_a - 1)
            else:
                state.shootout_b = max(0, state.shootout_b - 1)

    seq = (
        int(
            db.session.scalar(
                select(func.max(MatchEvent.seq)).where(MatchEvent.match_id == match.id)
            )
            or 0
        )
        + 1
    )
    undo = MatchEvent(
        match_id=match.id,
        seq=seq,
        client_uuid=client_uuid,
        event_type="undo",
        payload={"target_event_id": target.id, "target_event_type": target.event_type},
        actor_id=actor.id,
        match_version=match.version + 1,
        correction_of_id=target.id,
        reason=target.reason,
    )
    db.session.add(undo)
    state.last_event_seq = seq
    match.version += 1
    match.score_summary = {"a": state.score_a, "b": state.score_b}
    if state.status == "completed":
        match.winner_side = engine.winner_side(_state_dict(state))
        match.result_summary = _result_summary(match, _state_dict(state))
    update_later_rounds(match)
    db.session.commit()
    return state_payload(match)


def match_player_stats(match: Match) -> list[dict]:
    rows = {}
    for lineup in _lineups(match):
        rows[lineup.player_id] = {
            "player_id": lineup.player_id,
            "player_name": lineup.player.display_name,
            "side": lineup.side,
            "starter": lineup.is_starter,
            "goals": 0,
            "assists": 0,
            "yellow_cards": 0,
            "red_cards": 0,
        }
    events = db.session.scalars(
        select(FootballEvent).where(
            FootballEvent.match_id == match.id,
            FootballEvent.is_void.is_(False),
        )
    ).all()
    for event in events:
        if event.player_id and event.player_id in rows:
            row = rows[event.player_id]
            if event.event_type in {"goal", "penalty_goal"}:
                row["goals"] += 1
            elif event.event_type == "yellow_card":
                row["yellow_cards"] += 1
            elif event.event_type == "red_card":
                row["red_cards"] += 1
        if (
            event.related_player_id
            and event.related_player_id in rows
            and event.event_type in {"goal", "penalty_goal"}
        ):
            rows[event.related_player_id]["assists"] += 1
    return sorted(
        rows.values(),
        key=lambda row: (row["side"], not row["starter"], row["player_name"]),
    )


def career_player_stats(player_id: int) -> dict:
    events = db.session.scalars(
        select(FootballEvent).where(
            FootballEvent.player_id == player_id,
            FootballEvent.is_void.is_(False),
        )
    ).all()
    lineups = db.session.scalars(
        select(FootballLineup)
        .where(FootballLineup.player_id == player_id)
        .options(joinedload(FootballLineup.match))
    ).all()
    stats = {
        "appearances": len(lineups),
        "starts": sum(1 for lineup in lineups if lineup.is_starter),
        "goals": 0,
        "assists": 0,
        "yellow_cards": 0,
        "red_cards": 0,
        "wins": 0,
        "draws": 0,
        "losses": 0,
    }
    for event in events:
        if event.event_type in {"goal", "penalty_goal"}:
            stats["goals"] += 1
        elif event.event_type == "yellow_card":
            stats["yellow_cards"] += 1
        elif event.event_type == "red_card":
            stats["red_cards"] += 1
    assists = db.session.scalars(
        select(FootballEvent).where(
            FootballEvent.related_player_id == player_id,
            FootballEvent.is_void.is_(False),
            FootballEvent.event_type.in_(("goal", "penalty_goal")),
        )
    ).all()
    stats["assists"] = len(assists)
    for lineup in lineups:
        if lineup.match.status != "completed":
            continue
        if lineup.match.winner_side is None:
            stats["draws"] += 1
        elif lineup.match.winner_side == lineup.side:
            stats["wins"] += 1
        else:
            stats["losses"] += 1
    return stats


def player_choices_for_side(match: Match, side: str):
    team = _side_team(match, side)
    return [
        (membership.player_id, membership.player.display_name)
        for membership in _team_roster(team.id)
    ]
