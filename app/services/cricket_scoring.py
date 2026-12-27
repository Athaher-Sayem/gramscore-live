from __future__ import annotations

from datetime import UTC, datetime

from app.extensions import db
from app.models import (
    CricketDelivery,
    CricketInnings,
    CricketWicket,
    Match,
    MatchEvent,
)
from app.services.cricket_common import (
    as_int,
    available_batters,
    batter_runs,
    get_or_create_state,
    lineups,
    player_choices_for_side,
    replay_innings,
    validate_bowler,
)
from app.services.cricket_scorecard import score_summary, scorecard
from app.services.cricket_setup import setup_match, setup_second_innings
from app.services.progression import update_later_rounds
from app.services.scoring import cricket as engine
from sqlalchemy import func, select

__all__ = [
    "CricketVersionConflict",
    "get_or_create_state",
    "lineups_for_match",
    "player_choices_for_side",
    "record_delivery",
    "setup_match",
    "setup_second_innings",
    "state_payload",
    "undo_last_delivery",
]


class CricketVersionConflict(Exception):
    def __init__(self, current_version: int):
        self.current_version = current_version
        super().__init__("The match has changed since this action was prepared.")


def lineups_for_match(match: Match, side: str | None = None):
    return lineups(match, side)


def state_payload(match: Match) -> dict:
    state = get_or_create_state(match)
    now = datetime.now(UTC)
    payload = {
        "match": {
            "id": match.id,
            "slug": match.slug,
            "status": match.status,
            "version": match.version,
            "tournament": match.tournament.name if match.tournament else None,
            "round": match.round_name,
        },
        "state": {
            "status": state.status,
            "innings_number": state.innings_number,
            "target": state.target,
            "toss_winner_side": state.toss_winner_side,
            "toss_decision": state.toss_decision,
        },
        "sides": {
            label: {
                "display_name": match.side(label).display_name_snapshot
                if match.side(label)
                else "TBD",
                "entry_id": match.side(label).entry_id if match.side(label) else None,
            }
            for label in ("A", "B")
        },
        "lineups": [
            {
                "id": row.id,
                "side": row.side,
                "player_id": row.player_id,
                "player_name": row.player.display_name,
                "batting_order": row.batting_order,
                "is_captain": row.is_captain,
                "is_wicketkeeper": row.is_wicketkeeper,
            }
            for row in lineups(match)
        ],
        "server_time": now.isoformat(),
        "etag": f'W/"cricket-{match.id}-v{match.version}"',
        "score": {
            "a": {"runs": 0, "wickets": 0, "overs": "0.0", "balls_per_over": 6},
            "b": {"runs": 0, "wickets": 0, "overs": "0.0", "balls_per_over": 6},
        },
    }
    innings = state.current_innings
    if innings is None:
        payload["scorecard"] = None
        return payload
    current = replay_innings(innings)
    payload["scorecard"] = scorecard(match, innings, current)
    payload["score"] = score_summary(match, innings, current)
    payload["available_bowlers"] = [
        (row.player_id, row.player.display_name) for row in lineups(match, innings.bowling_side)
    ]
    return payload


def record_delivery(
    match_id: int,
    *,
    actor,
    payload: dict,
    client_uuid: str,
    expected_version: int,
) -> dict:
    if not client_uuid:
        raise ValueError("A client UUID is required.")
    match = db.session.execute(
        select(Match).where(Match.id == match_id).with_for_update()
    ).scalar_one_or_none()
    if match is None or match.sport.code != "cricket":
        raise ValueError("Cricket match not found.")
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
        raise CricketVersionConflict(match.version)

    state = get_or_create_state(match)
    innings = state.current_innings
    if innings is None or innings.status != "in_progress":
        raise ValueError("Set up the current innings before scoring.")

    current = replay_innings(innings)
    payload = dict(payload or {})
    runs_batter = as_int(payload.get("runs_batter")) or 0
    extras_type = payload.get("extras_type")
    extras_runs = as_int(payload.get("extras_runs")) or 0
    is_wicket = bool(payload.get("is_wicket"))
    wicket_type = payload.get("wicket_type")
    dismissed_id = as_int(payload.get("dismissed_player_id"))
    new_batter_id = as_int(payload.get("new_batter_id"))
    fielder_id = as_int(payload.get("fielder_id"))
    new_bowler_id = as_int(payload.get("new_bowler_id"))

    if extras_type not in engine.EXTRAS_TYPES:
        raise ValueError("Choose a valid extra type.")
    if not 0 <= runs_batter <= 6:
        raise ValueError("Batter runs must be between 0 and 6.")
    if not 0 <= extras_runs <= 12:
        raise ValueError("Extra runs must be between 0 and 12.")
    if extras_type is None and extras_runs:
        raise ValueError("Choose an extra type for extra runs.")
    if extras_type in {"wide", "bye", "leg_bye", "penalty"} and runs_batter:
        raise ValueError("Batter runs cannot be combined with this extra.")
    if is_wicket:
        if wicket_type not in engine.WICKET_TYPES:
            raise ValueError("Choose a valid wicket type.")
        if extras_type in {"wide", "no_ball"} and wicket_type not in {
            "run_out",
            "stumped",
        }:
            raise ValueError("Only a run out or stumping is possible on a wide or no-ball.")
        if dismissed_id not in {current.get("striker_id"), current.get("non_striker_id")}:
            raise ValueError("The dismissed player must be one of the two batters.")
        if wicket_type in {"caught", "run_out", "stumped"} and fielder_id is None:
            raise ValueError("Select the fielder involved in the dismissal.")
        if new_batter_id is not None:
            available = {player_id for player_id, _ in available_batters(match, innings, current)}
            if new_batter_id not in available:
                raise ValueError("The incoming batter is not available.")
    if fielder_id is not None:
        bowling_lineup = {row.player_id for row in lineups(match, innings.bowling_side)}
        if fielder_id not in bowling_lineup:
            raise ValueError("The fielder must be in the fielding lineup.")

    if current.get("bowler_id") is None:
        if new_bowler_id is None:
            raise ValueError("Select the bowler for the new over.")
        validate_bowler(
            innings,
            new_bowler_id,
            current.get("last_bowler_id"),
            int((match.ruleset_snapshot or {}).get("bowler_max_overs", 4)),
        )
        delivery_bowler_id = new_bowler_id
    else:
        delivery_bowler_id = current["bowler_id"]
        if new_bowler_id and new_bowler_id != delivery_bowler_id:
            raise ValueError("The selected bowler is not the current bowler.")

    over_number, ball_in_over = engine.next_ball(current)
    striker_id = current["striker_id"]
    non_striker_id = current["non_striker_id"]
    delivery_payload = {
        "batter_id": striker_id,
        "non_striker_id": non_striker_id,
        "bowler_id": delivery_bowler_id,
        "runs_batter": runs_batter,
        "extras_type": extras_type,
        "extras_runs": extras_runs,
        "is_wicket": is_wicket,
        "wicket_type": wicket_type,
        "dismissed_player_id": dismissed_id,
        "new_batter_id": new_batter_id,
    }
    new_state = engine.apply_delivery(current, delivery_payload)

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
        event_type="cricket_delivery",
        payload={
            **delivery_payload,
            "over_number": over_number,
            "ball_in_over": ball_in_over,
            "fielder_id": fielder_id,
            "new_bowler_id": new_bowler_id,
        },
        actor_id=actor.id,
        match_version=match.version + 1,
    )
    db.session.add(event)
    db.session.flush()

    delivery = CricketDelivery(
        match_id=match.id,
        innings_id=innings.id,
        event_id=event.id,
        over_number=over_number,
        ball_in_over=ball_in_over,
        batter_id=striker_id,
        non_striker_id=non_striker_id,
        bowler_id=delivery_bowler_id,
        new_batter_id=new_batter_id,
        runs_batter=runs_batter,
        extras_type=extras_type,
        extras_runs=extras_runs,
        is_legal_ball=extras_type not in {"wide", "no_ball", "penalty"},
        is_wicket=is_wicket,
    )
    db.session.add(delivery)
    db.session.flush()

    if is_wicket:
        credit_bowler = wicket_type in engine.BOWLER_CREDIT_TYPES
        dismissed_runs = batter_runs(innings, dismissed_id)
        if dismissed_id == striker_id:
            dismissed_runs += runs_batter
        db.session.add(
            CricketWicket(
                match_id=match.id,
                innings_id=innings.id,
                delivery_id=delivery.id,
                dismissed_player_id=dismissed_id,
                wicket_type=wicket_type,
                bowler_id=delivery_bowler_id if credit_bowler else None,
                fielder_id=fielder_id,
                batter_runs_at_dismissal=dismissed_runs,
                team_runs_at_dismissal=new_state["runs"],
            )
        )

    innings.runs = new_state["runs"]
    innings.wickets = new_state["wickets"]
    innings.legal_balls = new_state["legal_balls"]
    innings.wides = new_state["wides"]
    innings.no_balls = new_state["no_balls"]
    innings.byes = new_state["byes"]
    innings.leg_byes = new_state["leg_byes"]
    innings.penalty_runs = new_state["penalty_runs"]
    innings.status = new_state["status"]
    state.last_event_seq = seq
    match.version += 1

    if new_state["completed"]:
        innings.ended_at = datetime.now(UTC)
        if innings.innings_number == 1:
            second = CricketInnings(
                match_id=match.id,
                innings_number=2,
                batting_side=innings.bowling_side,
                bowling_side=innings.batting_side,
                target=new_state["runs"] + 1,
                status="pending_setup",
                max_overs=innings.max_overs,
                max_wickets=innings.max_wickets,
                balls_per_over=innings.balls_per_over,
            )
            db.session.add(second)
            db.session.flush()
            state.current_innings_id = second.id
            state.innings_number = 2
            state.target = second.target
            state.status = "interval"
            match.status = "interval"
        else:
            state.status = "completed"
            match.status = "completed"
            match.ended_at = datetime.now(UTC)
            target = innings.target or 0
            if new_state["runs"] >= target:
                match.winner_side = innings.batting_side
                match.result_summary = (
                    f"{match.side(innings.batting_side).display_name_snapshot} won by "
                    f"{new_state['max_wickets'] - new_state['wickets']} wickets"
                )
            elif new_state["runs"] == target - 1:
                match.winner_side = None
                match.result_summary = "Match tied"
            else:
                match.winner_side = innings.bowling_side
                match.result_summary = (
                    f"{match.side(innings.bowling_side).display_name_snapshot} won by "
                    f"{target - 1 - new_state['runs']} runs"
                )
    else:
        match.status = "live"

    match.score_summary = score_summary(match, innings, new_state)
    if match.status == "completed":
        update_later_rounds(match)
    db.session.commit()
    return state_payload(match)


def undo_last_delivery(
    match_id: int,
    *,
    actor,
    reason: str,
    client_uuid: str,
    expected_version: int,
) -> dict:
    if not client_uuid:
        raise ValueError("A client UUID is required.")
    match = db.session.execute(
        select(Match).where(Match.id == match_id).with_for_update()
    ).scalar_one_or_none()
    if match is None or match.sport.code != "cricket":
        raise ValueError("Cricket match not found.")
    existing = db.session.scalar(
        select(MatchEvent).where(
            MatchEvent.match_id == match.id,
            MatchEvent.client_uuid == client_uuid,
        )
    )
    if existing is not None:
        return state_payload(match)
    if expected_version != match.version:
        raise CricketVersionConflict(match.version)

    state = get_or_create_state(match)
    current = state.current_innings
    if current is None:
        raise ValueError("There is no delivery to undo.")

    pending_second: CricketInnings | None = None
    if current.status == "pending_setup" and current.innings_number == 2:
        innings = db.session.scalar(
            select(CricketInnings).where(
                CricketInnings.match_id == match.id,
                CricketInnings.innings_number == 1,
            )
        )
        if innings is None:
            raise ValueError("There is no delivery to undo.")
        pending_second = current
    elif current.status in {
        "in_progress",
        "all_out",
        "overs_completed",
        "target_reached",
    }:
        innings = current
    else:
        raise ValueError("Undo is not available for this innings.")

    delivery = db.session.scalar(
        select(CricketDelivery)
        .where(
            CricketDelivery.innings_id == innings.id,
            CricketDelivery.is_void.is_(False),
        )
        .order_by(CricketDelivery.id.desc())
        .limit(1)
    )
    if delivery is None:
        raise ValueError("There is no delivery to undo.")
    delivery.is_void = True
    target_event = db.session.get(MatchEvent, delivery.event_id)
    if target_event is not None:
        target_event.voided_at = datetime.now(UTC)
        target_event.voided_by_id = actor.id
    wicket = db.session.scalar(
        select(CricketWicket).where(CricketWicket.delivery_id == delivery.id)
    )
    if wicket is not None:
        wicket.is_void = True

    seq = (
        int(
            db.session.scalar(
                select(func.max(MatchEvent.seq)).where(MatchEvent.match_id == match.id)
            )
            or 0
        )
        + 1
    )
    db.session.add(
        MatchEvent(
            match_id=match.id,
            seq=seq,
            client_uuid=client_uuid,
            event_type="undo",
            payload={"target_event_id": delivery.event_id},
            actor_id=actor.id,
            match_version=match.version + 1,
            correction_of_id=delivery.event_id,
            reason=(reason or "").strip() or "Scorer correction",
        )
    )

    if pending_second is not None:
        state.current_innings_id = innings.id
        state.innings_number = innings.innings_number
        state.target = None
        db.session.flush()
        db.session.delete(pending_second)
        db.session.flush()

    innings.ended_at = None
    state.status = "live"
    match.status = "live"
    match.ended_at = None
    match.winner_side = None
    match.result_summary = None

    new_state = replay_innings(innings)
    innings.runs = new_state["runs"]
    innings.wickets = new_state["wickets"]
    innings.legal_balls = new_state["legal_balls"]
    innings.wides = new_state["wides"]
    innings.no_balls = new_state["no_balls"]
    innings.byes = new_state["byes"]
    innings.leg_byes = new_state["leg_byes"]
    innings.penalty_runs = new_state["penalty_runs"]
    innings.status = new_state["status"]
    state.last_event_seq = seq
    match.version += 1
    match.score_summary = score_summary(match, innings, new_state)
    update_later_rounds(match)
    db.session.commit()
    return state_payload(match)
